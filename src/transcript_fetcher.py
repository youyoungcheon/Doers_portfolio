"""transcript-fetcher: yt-dlp로 타임스탬프 자막 + 메타데이터 취득.

- fixture 모드: data/fixtures/transcripts/*.json 로드 (동일 스키마)
- youtube 모드: yt-dlp -j (메타) + --write-auto-subs (VTT) → out/check/cache/ 캐시
- 자막 없음 → has_transcript=False 로 반환. 추측으로 cue 를 만들지 않는다.
"""
import glob
import html
import json
import os
import re
import subprocess
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import ROOT, load_json

CACHE_DIR = os.path.join(ROOT, "out", "check", "cache")

_TS_RE = re.compile(r"(\d{2}):(\d{2}):(\d{2})[.,](\d{3})")
_TAG_RE = re.compile(r"<[^>]+>")


def _parse_vtt_ts(ts):
    m = _TS_RE.search(ts)
    if not m:
        return None
    h, mi, s, ms = (int(x) for x in m.groups())
    return h * 3600 + mi * 60 + s + ms / 1000


def parse_vtt(text):
    """VTT → cues. 자동자막의 롤링(이전 줄 반복) 중복 제거."""
    cues = []
    last_line = None
    for block in re.split(r"\n\s*\n", text):
        lines = [ln for ln in block.strip().splitlines() if ln.strip()]
        ts_idx = next((i for i, ln in enumerate(lines) if "-->" in ln), None)
        if ts_idx is None:
            continue
        start_s, _, end_s = lines[ts_idx].partition("-->")
        start, end = _parse_vtt_ts(start_s), _parse_vtt_ts(end_s)
        if start is None or end is None:
            continue
        for ln in lines[ts_idx + 1:]:
            clean = html.unescape(_TAG_RE.sub("", ln)).strip()
            if not clean or clean == last_line:
                continue
            cues.append({"start": round(start, 2), "end": round(end, 2), "text": clean})
            last_line = clean
    return cues


def fetch_fixture(fixture_path):
    return load_json(fixture_path)


def fetch_youtube(url, use_cache=True):
    os.makedirs(CACHE_DIR, exist_ok=True)
    try:
        meta = json.loads(subprocess.run(
            ["yt-dlp", "-j", "--no-warnings", "--", url],
            capture_output=True, text=True, timeout=120, check=True).stdout)
    except (subprocess.CalledProcessError, subprocess.TimeoutExpired,
            FileNotFoundError, json.JSONDecodeError) as e:
        # 영상 비공개/삭제/네트워크 오류/yt-dlp 부재 → 추측하지 않고 검증 불가로 반환
        detail = getattr(e, "stderr", "") or str(e)
        return {"video_id": url, "title": "", "has_transcript": False,
                "description": "", "chapters": [], "cues": [],
                "fetch_error": detail.strip()[:300]}
    video_id = meta["id"]
    cache_path = os.path.join(CACHE_DIR, f"{video_id}.json")
    if use_cache and os.path.exists(cache_path):
        with open(cache_path, encoding="utf-8") as f:
            return json.load(f)

    subprocess.run(
        ["yt-dlp", "--skip-download", "--write-subs", "--write-auto-subs",
         "--sub-langs", "ko,ko-orig,en", "--sub-format", "vtt",
         "--no-warnings", "-o", os.path.join(CACHE_DIR, "%(id)s"), "--", url],
        capture_output=True, text=True, timeout=180)

    cues = []
    for lang in ("ko", "ko-orig", "en"):
        matches = glob.glob(os.path.join(CACHE_DIR, f"{video_id}.{lang}*.vtt"))
        if matches:
            with open(matches[0], encoding="utf-8") as f:
                cues = parse_vtt(f.read())
            break

    transcript = {
        "video_id": video_id,
        "title": meta.get("title", ""),
        "has_transcript": bool(cues),
        "description": meta.get("description", ""),
        "chapters": [{"title": c.get("title", ""), "start": c.get("start_time", 0)}
                     for c in (meta.get("chapters") or [])],
        "cues": cues,
    }
    with open(cache_path, "w", encoding="utf-8") as f:
        json.dump(transcript, f, ensure_ascii=False, indent=2)
    return transcript


def fetch(video_ref):
    """video_ref: videos.json 엔트리(dict) 또는 URL 문자열."""
    if isinstance(video_ref, str):
        return fetch_youtube(video_ref)
    if video_ref.get("source") == "fixture":
        return fetch_fixture(video_ref["fixture"])
    return fetch_youtube(video_ref["url"])


if __name__ == "__main__":
    result = fetch(sys.argv[1])
    print(json.dumps(result, ensure_ascii=False, indent=2))
