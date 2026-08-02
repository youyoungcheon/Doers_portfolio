"""Google Drive 어댑터. mock: 업로드 로그만 남기고 로컬 경로 기반 가짜 링크 반환."""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
from common import OUT
from adapters import adapter_mode, fallback_warning


def upload(path):
    if adapter_mode() == "real":
        print(fallback_warning("drive"), file=sys.stderr)
    link = f"mock://drive/{os.path.basename(path)}"
    log = os.path.join(OUT, "report", "drive_log.md")
    os.makedirs(os.path.dirname(log), exist_ok=True)
    with open(log, "a", encoding="utf-8") as f:
        f.write(f"- upload: {path} → {link}\n")
    return link
