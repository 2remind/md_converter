"""여러 모듈이 함께 쓰는 예외."""


class ConvertError(Exception):
    """변환 실패. str(e)가 사용자에게 그대로 보일 문구다."""


class Cancelled(Exception):
    """사용자가 변환을 취소함."""
