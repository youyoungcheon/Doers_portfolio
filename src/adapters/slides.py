"""Google Slides 어댑터. mock: 마크다운 문서로 대체 (템플릿 구조는 동일)."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import save_text
from adapters import adapter_mode, fallback_warning


def create_presentation(path, markdown):
    if adapter_mode() == "real":
        print(fallback_warning("slides"), file=sys.stderr)
    save_text(path, markdown)
    return path
