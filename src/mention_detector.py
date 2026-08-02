"""mention-detector: 자막 텍스트 × products.json 매칭.

원칙 (CLAUDE.md):
- 근거(evidence)는 반드시 발화 원문 인용. 인용 못 하면 검출로 인지 않는다.
- 추론으로 타임스탬프를 생성하지 않는다. 챕터 추정은 confidence: low.

strict=True (v1): 짧은 일반명사 별칭(정규화 2자 이하)은 ±2 cue 안에
브랜드 문맥이 있을 때만 인정. 상품 단독 검출은 별칭 3자 이상 + 카탈로그
유일성 필요 → '테니스 코트', '크림 파스타' 류 오탐 차단.
strict=False (v0): 별칭이 보이면 모두 검출 (오탐률 비교 측정용).
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import normalize

MERGE_GAP = 10     # 같은 브랜드 hit 병합 간격(초)
EXTEND_GAP = 20    # 무언급 후속 cue 로 구간을 연장할 최대 간격(초)
EXTEND_CAP = 30    # 마지막 hit cue 이후 연장 상한(초) — 촘촘한 자동자막 대비
CHAPTER_SPAN = 35  # 챕터 추정 구간 기본 길이(초)
WEAK_LEN = 2       # 이 길이 이하 별칭은 '약한 별칭'


def build_index(catalog):
    index = []
    for b in catalog["brands"]:
        brand_aliases = {normalize(a) for a in b["aliases"] + [b["brand_name"], b["brand_id"]]}
        brand_aliases = {a for a in brand_aliases if len(a) >= 2}
        product_aliases = {}
        for p in b["products"]:
            for a in p["aliases"] + [p["name"]]:
                na = normalize(a)
                if len(na) >= 2:
                    product_aliases[na] = p["id"]
        index.append({"brand_id": b["brand_id"], "brand_name": b["brand_name"],
                      "brand_aliases": brand_aliases, "product_aliases": product_aliases})
    return index


def _alias_owners(index):
    """상품 별칭 → 소유 상품 수 (카탈로그 유일성 판단)."""
    owners = {}
    for b in index:
        for alias in b["product_aliases"]:
            owners[alias] = owners.get(alias, 0) + 1
    return owners


def _scan_cue(norm_text, index):
    """한 cue 에서 별칭 매칭. 긴 별칭 우선, 매칭 구간은 마스킹해 중복 매칭 방지."""
    hits = []  # {kind: brand|product, brand_id, product_id, alias}
    text = norm_text
    all_aliases = []
    for b in index:
        for a in b["brand_aliases"]:
            all_aliases.append((a, "brand", b["brand_id"], None))
        for a, pid in b["product_aliases"].items():
            all_aliases.append((a, "product", b["brand_id"], pid))
    for alias, kind, brand_id, pid in sorted(all_aliases, key=lambda x: -len(x[0])):
        idx = text.find(alias)
        if idx >= 0:
            hits.append({"kind": kind, "brand_id": brand_id, "product_id": pid, "alias": alias})
            text = text[:idx] + "▮" * len(alias) + text[idx + len(alias):]
    return hits


def detect(transcript, catalog, strict=True):
    if not transcript.get("has_transcript", True):
        return {"status": "NO_TRANSCRIPT", "mentions": []}

    index = build_index(catalog)
    owners = _alias_owners(index)
    cues = transcript.get("cues", [])
    cue_hits = [_scan_cue(normalize(c["text"]), index) for c in cues]

    def brand_context(i, brand_id):
        """±2 cue 안에 해당 브랜드의 '강한' 브랜드 별칭 hit 존재 여부."""
        for j in range(max(0, i - 2), min(len(cues), i + 3)):
            for h in cue_hits[j]:
                if h["kind"] == "brand" and h["brand_id"] == brand_id and len(h["alias"]) > WEAK_LEN:
                    return True
        return False

    # cue 단위 검출 확정
    accepted = []  # {cue_idx, brand_id, product_id, confidence}
    for i, hits in enumerate(cue_hits):
        for h in hits:
            if h["kind"] == "brand":
                if len(h["alias"]) > WEAK_LEN or not strict or brand_context(i, h["brand_id"]):
                    accepted.append({"cue_idx": i, "brand_id": h["brand_id"],
                                     "product_id": None, "confidence": "high"})
            else:  # product
                if brand_context(i, h["brand_id"]):
                    accepted.append({"cue_idx": i, "brand_id": h["brand_id"],
                                     "product_id": h["product_id"], "confidence": "high"})
                elif not strict:
                    accepted.append({"cue_idx": i, "brand_id": h["brand_id"],
                                     "product_id": h["product_id"], "confidence": "mid"})
                elif len(h["alias"]) > WEAK_LEN and owners.get(h["alias"], 0) == 1:
                    accepted.append({"cue_idx": i, "brand_id": h["brand_id"],
                                     "product_id": h["product_id"], "confidence": "mid"})

    # 브랜드별 세그먼트 병합
    mentions = []
    by_brand = {}
    for a in accepted:
        by_brand.setdefault(a["brand_id"], []).append(a)
    brand_names = {b["brand_id"]: b["brand_name"] for b in index}
    for brand_id, items in by_brand.items():
        items.sort(key=lambda a: a["cue_idx"])
        groups = [[items[0]]]
        for a in items[1:]:
            prev_cue = cues[groups[-1][-1]["cue_idx"]]
            if cues[a["cue_idx"]]["start"] - prev_cue["end"] <= MERGE_GAP:
                groups[-1].append(a)
            else:
                groups.append([a])
        for g in groups:
            first, last = cues[g[0]["cue_idx"]], cues[g[-1]["cue_idx"]]
            end = last["end"]
            # 무언급 후속 cue 로 구간 연장 (다른 브랜드 hit / 상한 도달 시 중단)
            for j in range(g[-1]["cue_idx"] + 1, len(cues)):
                if cues[j]["start"] - end > EXTEND_GAP:
                    break
                if any(h["brand_id"] != brand_id for h in cue_hits[j]):
                    break
                if cues[j]["end"] - last["end"] > EXTEND_CAP:
                    break
                end = cues[j]["end"]
            conf = max((a["confidence"] for a in g), key=lambda c: {"high": 2, "mid": 1, "low": 0}[c])
            product = next((a["product_id"] for a in g if a["product_id"]), None)
            mentions.append({
                "brand": brand_id, "brand_name": brand_names[brand_id], "product": product,
                "start": first["start"], "end": end,
                "evidence": first["text"], "confidence": conf, "source": "speech",
            })

    # 챕터 추정 (발화 근거 없는 구간만, confidence: low)
    chapters = transcript.get("chapters", [])
    for ci, ch in enumerate(chapters):
        nt = normalize(ch.get("title", ""))
        for b in index:
            alias = next((a for a in sorted(b["brand_aliases"], key=len, reverse=True)
                          if len(a) > WEAK_LEN and a in nt), None)
            if not alias:
                continue
            ch_start = ch.get("start", 0)
            ch_end = chapters[ci + 1]["start"] if ci + 1 < len(chapters) else None
            if ch_end is None:
                last_cue_end = cues[-1]["end"] if cues else ch_start + CHAPTER_SPAN
                ch_end = max(ch_start + CHAPTER_SPAN, last_cue_end)
            overlap = any(m["brand"] == b["brand_id"] and m["start"] < ch_end and m["end"] > ch_start
                          for m in mentions)
            if overlap:
                continue
            product = next((pid for a, pid in sorted(b["product_aliases"].items(),
                                                     key=lambda x: -len(x[0])) if a in nt), None)
            mentions.append({
                "brand": b["brand_id"], "brand_name": b["brand_name"], "product": product,
                "start": ch_start, "end": ch_end,
                "evidence": f"챕터명 '{ch.get('title', '')}' (발화 근거 없음)",
                "confidence": "low", "source": "chapter",
            })

    mentions.sort(key=lambda m: m["start"])
    return {"status": "OK", "mentions": mentions}
