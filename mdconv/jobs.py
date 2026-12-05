"""변환할 파일들을 일꾼 프로세스에 줄 작업(Job)으로 나누고 일꾼 수를 정한다."""

from dataclasses import dataclass
from math import ceil
from pathlib import Path

from mdconv.pdf import pdf_page_count


@dataclass(frozen=True)
class Job:
    """일꾼 하나가 한 번에 맡는 일: PDF의 쪽 묶음 하나, 또는 HWPX 파일 하나."""

    file_index: int
    path: Path
    first: int | None  # 시작 쪽(0부터 셈). None이면 HWPX
    last: int | None  # 이 쪽 앞까지


@dataclass
class Plan:
    """작업 목록, PDF의 쪽수, 열 수 없는 파일의 오류. 사전의 열쇠는 파일 번호다."""

    jobs: list[Job]
    page_counts: dict[int, int]
    errors: dict[int, Exception]


def max_workers(cpu: int | None) -> int:
    """CPU 수에 맞는 일꾼 수(1~4). 화면이 멈추지 않게 CPU 하나는 남긴다."""
    return max(1, min(4, (cpu or 2) - 1))


def chunk_ranges(pages: int, workers: int, limit: int = 8) -> list[tuple[int, int]]:
    """pages 쪽을 일꾼에게 고르게 돌아갈 (시작, 끝) 묶음들로 나눈다. 한 묶음은 limit 쪽까지."""
    size = min(limit, max(1, ceil(pages / workers)))
    return [(first, min(first + size, pages)) for first in range(0, pages, size)]


def plan_jobs(files: list[Path], workers: int) -> Plan:
    """파일 순서대로 작업을 만든다. 쪽수를 알 수 없는 PDF는 errors에 담고 나머지는 계속한다."""
    plan = Plan([], {}, {})
    for index, path in enumerate(files):
        if path.suffix.lower() != ".pdf":
            plan.jobs.append(Job(index, path, None, None))
            continue
        try:
            pages = pdf_page_count(path)
        except Exception as e:  # 한 파일의 실패가 다른 파일 변환을 막지 않게
            plan.errors[index] = e
            continue
        plan.page_counts[index] = pages
        plan.jobs.extend(Job(index, path, first, last) for first, last in chunk_ranges(pages, workers))
    return plan
