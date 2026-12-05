"""프로세스 풀로 변환을 실행하고 진행 이벤트를 알린다. 화면은 모른다.

작업(Job)은 일꾼 프로세스가 변환하고, 묶음 합치기와 파일 저장은 run()을 부른 프로세스가 한다.
"""

import contextlib
import multiprocessing as mp
import os
import queue
import threading
import time
from collections import Counter
from collections.abc import Callable
from concurrent.futures import FIRST_COMPLETED, Future, ProcessPoolExecutor, wait
from dataclasses import dataclass
from pathlib import Path

from mdconv.errors import Cancelled, ConvertError
from mdconv.files import unique_path, write_markdown
from mdconv.hwpx import hwpx_to_md
from mdconv.jobs import Job, Plan, max_workers, plan_jobs
from mdconv.pdf import PdfPart, convert_pages, join_parts, limit_ai_threads

POLL_SECONDS = 0.2  # 취소 요청과 쪽 진행을 확인하는 간격


@dataclass(frozen=True)
class PageDone:
    """PDF의 쪽 하나를 마쳤다."""

    file_index: int
    done: int  # 이 파일에서 지금까지 마친 쪽수
    total: int


@dataclass(frozen=True)
class FileDone:
    """파일 하나가 끝났다. 성공이면 out_path, 실패면 error가 있다."""

    file_index: int
    name: str
    out_path: Path | None
    error: str | None


@dataclass(frozen=True)
class Finished:
    """실행 전체가 끝났다. 항상 마지막에 한 번 온다."""

    ok: int
    fail: int
    skipped: int  # 취소나 fatal 때문에 끝내지 못한 파일 수
    cancelled: bool
    elapsed: float  # 걸린 시간(초)
    fatal: str | None  # 변환 전체를 멈춘 예상 못 한 오류


def error_text(e: BaseException) -> str:
    """사용자에게 보일 오류 문구."""
    if isinstance(e, ConvertError):
        return str(e)
    return f"{type(e).__name__}: {e}"


# ── 일꾼 프로세스 ──

_page_queue = None  # 일꾼 → 실행: 쪽 하나를 마칠 때마다 파일 번호
_cancel_event = None  # 실행 → 일꾼: 취소 신호


def _init_worker(page_queue, cancel_event) -> None:
    global _page_queue, _cancel_event
    _page_queue, _cancel_event = page_queue, cancel_event
    # 여기서 예외가 나면 풀 전체가 망가진다. 실패하면 PDF 변환 때 다시 시도되어 그 파일의 오류가 된다.
    with contextlib.suppress(Exception):
        limit_ai_threads()


def _run_job(job: Job) -> str | PdfPart:
    """HWPX면 마크다운 글, PDF면 쪽 묶음의 변환 결과."""
    try:
        if job.first is None:
            if _cancel_event.is_set():
                raise Cancelled()
            return hwpx_to_md(job.path)
        return convert_pages(
            job.path,
            job.first,
            job.last,
            on_page=lambda: _page_queue.put(job.file_index),
            is_cancelled=_cancel_event.is_set,
        )
    except (ConvertError, Cancelled):
        raise
    except Exception as e:
        # 라이브러리의 예외는 프로세스 사이로 옮기지 못해 풀이 망가질 수 있으므로 문구로 바꿔 보낸다
        raise ConvertError(error_text(e)) from None


# ── 실행 ──


class ConversionRun:
    """파일 목록 하나를 변환하는 실행 한 번. 진행은 emit으로 이벤트를 보내 알린다."""

    def __init__(
        self,
        files: list[Path],
        out_dir: Path | None,
        emit: Callable[[object], None],
        workers: int | None = None,
    ):
        self._files = list(files)
        self._out_dir = out_dir  # None이면 원본 파일이 있는 폴더
        self._emit = emit
        self._workers = workers or max_workers(os.cpu_count())
        self._cancel = threading.Event()
        self._used: set[str] = set()  # 이번 실행에서 고른 저장 경로
        self._ok = 0
        self._fail = 0
        self._pages_done: Counter[int] = Counter()
        self._closed: set[int] = set()  # 성공이든 실패든 끝난 파일

    def cancel(self) -> None:
        """취소를 요청한다. 다른 스레드에서 불러도 된다."""
        self._cancel.set()

    def run(self) -> None:
        """변환이 끝날 때까지 돌아오지 않는다. 마지막에 Finished를 한 번 보낸다."""
        start = time.perf_counter()
        fatal = None
        try:
            self._convert()
        except Exception as e:  # 화면이 끝나기를 계속 기다리지 않게
            fatal = error_text(e)
        skipped = len(self._files) - self._ok - self._fail
        self._emit(Finished(
            ok=self._ok,
            fail=self._fail,
            skipped=skipped,
            cancelled=self._cancel.is_set() and skipped > 0,
            elapsed=time.perf_counter() - start,
            fatal=fatal,
        ))

    def _convert(self) -> None:
        plan = plan_jobs(self._files, self._workers)
        for index, error in plan.errors.items():
            self._failed(index, error)
        if not plan.jobs or self._cancel.is_set():
            return

        page_queue, cancel_event = mp.Queue(), mp.Event()
        pending: set[Future] = set()
        with ProcessPoolExecutor(
            max_workers=min(self._workers, len(plan.jobs)),
            initializer=_init_worker,
            initargs=(page_queue, cancel_event),
        ) as pool:
            try:
                jobs: dict[Future, Job] = {}
                for job in plan.jobs:
                    future = pool.submit(_run_job, job)
                    jobs[future] = job
                    pending.add(future)
                self._collect(plan, jobs, pending, page_queue, cancel_event)
            finally:
                # 중간에 예외로 빠져나온 경우: 남은 작업을 멈춘다. 일꾼은 보낸 쪽 알림이
                # 다 읽혀야 끝날 수 있으므로, 돌고 있는 작업이 끝날 때까지 큐를 비운다.
                if pending:
                    cancel_event.set()
                    _drop(pending, list(pending))
                while pending:
                    _read_all(page_queue)
                    pending.difference_update(wait(pending, timeout=POLL_SECONDS).done)
                _read_all(page_queue)

    def _collect(self, plan: Plan, jobs: dict[Future, Job], pending: set[Future], page_queue, cancel_event) -> None:
        """작업 결과를 모아 파일이 다 되면 저장한다. 끝난 작업은 pending에서 뺀다."""
        left = Counter(job.file_index for job in plan.jobs)  # 파일마다 남은 작업 수
        results: dict[int, dict[int | None, str | PdfPart]] = {}  # 파일 번호 → {시작 쪽: 결과}
        while pending:
            if self._cancel.is_set() and not cancel_event.is_set():
                cancel_event.set()
                _drop(pending, list(pending))  # 아직 시작 안 한 작업
            done = wait(pending, timeout=POLL_SECONDS, return_when=FIRST_COMPLETED).done
            self._report_pages(plan, page_queue)
            for future in sorted(done, key=lambda f: (jobs[f].file_index, jobs[f].first or 0)):
                pending.discard(future)
                job = jobs[future]
                index = job.file_index
                if index in self._closed:  # 다른 묶음이 이미 실패한 파일
                    continue
                try:
                    result = future.result()
                except Cancelled:
                    continue
                except Exception as e:
                    results.pop(index, None)
                    _drop(pending, [f for f in pending if jobs[f].file_index == index])
                    self._failed(index, e)
                    continue
                results.setdefault(index, {})[job.first] = result
                left[index] -= 1
                # 취소한 뒤에는 다 모인 파일도 저장하지 않는다
                if left[index] or self._cancel.is_set():
                    continue
                self._save(plan, index, results.pop(index))

    def _report_pages(self, plan: Plan, page_queue) -> None:
        for index in _read_all(page_queue):
            if index not in self._closed:
                self._page_done(plan, index, self._pages_done[index] + 1)

    def _page_done(self, plan: Plan, index: int, done: int) -> None:
        self._pages_done[index] = done
        self._emit(PageDone(index, done, plan.page_counts[index]))

    def _save(self, plan: Plan, index: int, got: dict[int | None, str | PdfPart]) -> None:
        # 쪽 알림은 작업 결과보다 늦게 올 수 있으므로, 파일을 끝내기 전에 전체 쪽까지 채운다
        total = plan.page_counts.get(index)
        if total is not None and self._pages_done[index] < total:
            self._page_done(plan, index, total)
        path = self._files[index]
        try:
            text = got[None] if total is None else join_parts([got[first] for first in sorted(got)])
            out = unique_path(self._out_dir or path.parent, path.stem, self._used)
            write_markdown(out, text)
        except Exception as e:  # 한 파일의 실패가 다른 파일 변환을 막지 않게
            self._failed(index, e)
            return
        self._closed.add(index)
        self._ok += 1
        self._emit(FileDone(index, path.name, out, None))

    def _failed(self, index: int, error: BaseException) -> None:
        self._closed.add(index)
        self._fail += 1
        self._emit(FileDone(index, self._files[index].name, None, error_text(error)))


def _drop(pending: set[Future], futures: list[Future]) -> None:
    """futures 가운데 아직 시작하지 않은 것을 취소하고 pending에서 뺀다. 돌고 있는 것은 남는다."""
    pending.difference_update([f for f in futures if f.cancel()])


def _read_all(page_queue) -> list[int]:
    """지금까지 일꾼이 보낸 쪽 알림(파일 번호)을 모두 꺼낸다."""
    items = []
    with contextlib.suppress(queue.Empty):
        while True:
            items.append(page_queue.get_nowait())
    return items
