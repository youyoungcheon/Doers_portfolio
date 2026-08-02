"""/check 오케스트레이터.

사용:
  python3 src/check_agent.py fx001_haul            # videos.json 의 video_id
  python3 src/check_agent.py <YouTube URL>
  옵션: --v0 (완화 매칭: 오탐 비교용), --json (JSON 출력), --no-write
"""
import argparse
import json
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import load_json
import transcript_fetcher
import mention_detector
import link_checker
import reviewer
import reporter


def run(target, strict=True, write_output=True):
    videos = {v["video_id"]: v for v in load_json("data/videos.json")["videos"]}
    video_ref = videos.get(target, target)
    catalog = load_json("data/products.json")

    transcript = transcript_fetcher.fetch(video_ref)
    detection = mention_detector.detect(transcript, catalog, strict=strict)
    links = link_checker.check(transcript, catalog)
    review = reviewer.review(transcript, detection, links, catalog)
    out_path = reporter.write(transcript, detection, links, review) if write_output else None

    return {
        "video_id": transcript.get("video_id"),
        "verdict": review["verdict"],
        "mentions": review.get("valid_mentions", []),
        "links": links,
        "issues": review["issues"],
        "queue": review["queue"],
        "out_path": out_path,
    }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("target", help="video_id (videos.json) 또는 YouTube/TikTok URL")
    ap.add_argument("--v0", action="store_true", help="완화 매칭 모드 (오탐 비교 측정용)")
    ap.add_argument("--json", action="store_true")
    ap.add_argument("--no-write", action="store_true")
    args = ap.parse_args()

    result = run(args.target, strict=not args.v0, write_output=not args.no_write)
    if args.json:
        print(json.dumps(result, ensure_ascii=False, indent=2))
    else:
        print(f"[{result['video_id']}] verdict: {result['verdict']}")
        print(f"  언급 {len(result['mentions'])}건 / 링크 {sum(1 for l in result['links'] if l['matched'])}"
              f"/{len(result['links'])} 매핑 / 이슈 {len(result['issues'])}건")
        if result["out_path"]:
            print(f"  → {result['out_path']}")


if __name__ == "__main__":
    main()
