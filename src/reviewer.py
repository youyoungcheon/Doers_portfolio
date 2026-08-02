"""reviewer: 독립 컨텍스트 검증자. 생성 측(detector/link_checker) 출력을 원본과 재대조.

CLAUDE.md 원칙:
- 생성한 에이전트가 자기 결과를 검수하지 않는다 → 이 모듈은 입력 원문만 신뢰.
- 정산에 영향을 주는 판정(노출/링크 유무)은 자동 확정하지 않는다. low/불일치 → 사람 큐.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import normalize
from mention_detector import build_index


def review(transcript, detection, links, catalog):
    issues = []
    queue = []  # 사람 확인 필요 항목

    if detection.get("status") == "NO_TRANSCRIPT":
        return {
            "verdict": "NO_TRANSCRIPT",
            "issues": ["자막 없음 — 텍스트 검증 불가. 추측 금지 원칙에 따라 사람 확인으로 이관"],
            "queue": [{"reason": "자막 없음", "detail": transcript.get("video_id", "")}],
        }

    index = {b["brand_id"]: b for b in build_index(catalog)}
    cue_texts = {c["text"] for c in transcript.get("cues", [])}
    valid_mentions = []

    for m in detection["mentions"]:
        # 1) 근거 인용 검증: 발화 검출은 evidence 가 cue 원문과 정확히 일치해야 함
        if m["source"] == "speech" and m["evidence"] not in cue_texts:
            issues.append(f"근거 인용 불일치: {m['brand']} — evidence 가 자막 원문에 없음")
            continue
        # 2) 별칭 재확인: evidence(또는 챕터명) 안에 해당 브랜드/상품 별칭 존재
        b = index.get(m["brand"])
        ne = normalize(m["evidence"])
        alias_ok = b and (any(a in ne for a in b["brand_aliases"])
                          or any(a in ne for a in b["product_aliases"]))
        if not alias_ok:
            issues.append(f"별칭 불일치: {m['brand']} — evidence 에서 별칭을 찾지 못함")
            continue
        if m["confidence"] == "low":
            queue.append({"reason": "low confidence — 사람 확인 필요",
                          "detail": f"{m['brand']} {m['start']}s ({m['evidence']})"})
        valid_mentions.append(m)

    # 3) 언급 ↔ 링크 정합
    mentioned = {m["brand"] for m in valid_mentions}
    linked = {l["brand"] for l in links if l["matched"]}
    for brand in sorted(mentioned - linked):
        issues.append(f"링크 미검출: {brand} 언급은 있으나 매핑된 링크 없음 — 정산 근거 불충분")
    for brand in sorted(linked - mentioned):
        issues.append(f"발화 근거 없음: {brand} 링크만 존재 — 무발화 노출 또는 오배치 가능성")
        queue.append({"reason": "링크만 존재 (발화 근거 없음)", "detail": brand})

    has_high = any(m["confidence"] == "high" for m in valid_mentions)
    if issues or queue:
        verdict = "FLAG"
    elif has_high:
        verdict = "PASS"
    else:
        verdict = "FLAG" if (valid_mentions or linked) else "PASS"

    return {"verdict": verdict, "issues": issues, "queue": queue,
            "valid_mentions": valid_mentions}
