"""reporter: Slack 포맷 결과 작성 → out/check/{video_id}.md + review_queue.md"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import OUT, fmt_ts, save_text


def render(transcript, detection, links, review):
    vid = transcript.get("video_id", "unknown")
    mentions = review.get("valid_mentions", detection.get("mentions", []))
    matched_links = [l for l in links if l["matched"]]
    lines = [f"# /check 결과: {vid}", ""]
    lines.append(f"영상: {transcript.get('title', '')}")
    lines.append("")

    if review["verdict"] == "NO_TRANSCRIPT":
        lines += ["⚠️ **검증 불가 — 자막 없음**", "",
                  "추측으로 판정하지 않습니다. 사람 확인 큐로 이관했습니다.", ""]
    else:
        mention_mark = "✅ YES" if mentions else "❌ NO"
        spans = ", ".join(f"{fmt_ts(m['start'])}~{fmt_ts(m['end'])}" for m in mentions)
        lines.append(f"상품 언급: {mention_mark}" + (f"  (구간: {spans})" if spans else ""))
        link_mark = "✅ YES" if matched_links else ("❌ NO" if not links else "⚠️ 미매핑만 존재")
        lines.append(f"링크: {link_mark}  ({len(links)}개 중 {len(matched_links)}개 매핑)")
        lines.append("")
        if mentions:
            lines.append("## 상세")
            link_by_brand = {}
            for l in matched_links:
                link_by_brand.setdefault(l["brand"], l["url"])
            for m in mentions:
                lines.append(f"- **{fmt_ts(m['start'])}~{fmt_ts(m['end'])}  "
                             f"{m['brand_name']}**" + (f" ({m['product']})" if m["product"] else ""))
                lines.append(f"  - 근거: \"{m['evidence']}\"    `confidence: {m['confidence']}`")
                url = link_by_brand.get(m["brand"])
                lines.append(f"  - 링크: {url} 🔗" if url else "  - 링크: (미검출) ⚠️")
                if m["confidence"] == "low":
                    lines.append("  - → **사람 확인 필요**")
            lines.append("")

    lines.append(f"## 리뷰어 판정: **{review['verdict']}**")
    for issue in review["issues"]:
        lines.append(f"- ⚠️ {issue}")
    lines.append("")
    return "\n".join(lines)


def write(transcript, detection, links, review):
    vid = transcript.get("video_id", "unknown")
    out_path = os.path.join(OUT, "check", f"{vid}.md")
    save_text(out_path, render(transcript, detection, links, review))

    queue_path = os.path.join(OUT, "check", "review_queue.md")
    existing = ""
    if os.path.exists(queue_path):
        with open(queue_path, encoding="utf-8") as f:
            existing = f.read()
    # 같은 영상의 기존 블록은 제거 후 최신 결과로 교체 (스테일 방지)
    blocks = [b for b in existing.split("\n\n") if b.strip() and not b.startswith(f"## {vid}\n") and b.strip() != f"## {vid}"]
    if review["queue"]:
        entry = "\n".join([f"## {vid}"] + [f"- [ ] {q['reason']}: {q['detail']}" for q in review["queue"]])
        blocks.append(entry)
    if blocks or review["queue"]:
        save_text(queue_path, "\n\n".join(blocks) + "\n")
    return out_path
