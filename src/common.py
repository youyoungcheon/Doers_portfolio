"""공통 유틸: 경로, 시간 포맷, 텍스트 정규화, confidence 순서."""
import json
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "data")
OUT = os.path.join(ROOT, "out")

CONFIDENCE_ORDER = {"high": 2, "mid": 1, "low": 0}


def load_json(path):
    with open(os.path.join(ROOT, path) if not os.path.isabs(path) else path, encoding="utf-8") as f:
        return json.load(f)


def save_json(path, obj):
    path = os.path.join(ROOT, path) if not os.path.isabs(path) else path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        json.dump(obj, f, ensure_ascii=False, indent=2)


def save_text(path, text):
    path = os.path.join(ROOT, path) if not os.path.isabs(path) else path
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8") as f:
        f.write(text)


def fmt_ts(seconds):
    seconds = int(round(seconds))
    m, s = divmod(seconds, 60)
    return f"{m}:{s:02d}"


def parse_ts(ts):
    parts = [int(p) for p in str(ts).split(":")]
    if len(parts) == 3:
        return parts[0] * 3600 + parts[1] * 60 + parts[2]
    if len(parts) == 2:
        return parts[0] * 60 + parts[1]
    return parts[0]


_NORM_RE = re.compile(r"[^0-9a-z가-힣ぁ-んァ-ン一-龯]")


def normalize(text):
    """소문자화 + 공백/문장부호 제거. 한글 자모/영문/숫자만 남김."""
    return _NORM_RE.sub("", str(text).lower())
