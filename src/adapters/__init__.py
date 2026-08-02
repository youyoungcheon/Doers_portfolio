"""외부 연동 어댑터. CLAUDE.md: 외부 연동은 반드시 이 계층을 통해서만.

ZVZO_ADAPTER_MODE=mock(기본)|real
real 모드에서 인증이 없으면 경고를 남기고 mock 으로 폴백한다.
"""
import os


def adapter_mode():
    return os.environ.get("ZVZO_ADAPTER_MODE", "mock")


def fallback_warning(name):
    return (f"[{name}] real 모드가 요청되었지만 인증 정보가 없습니다. "
            f"mock 으로 폴백합니다 (조직 인증 발급 후 real 구현만 채우면 됨)")
