"""/report 파이프라인: collector → analyst → writer → reviewer → chart-maker → 배포(mock).

원칙 (report-format 스킬):
- 모든 수치는 collector 출력에서만. writer 는 ledger 를 통해서만 숫자를 기입.
- 원인 단정 금지 ("~때문입니다" X). 이상치는 사실 + '관련 있어 보임' 까지만.
- 주목 사항은 이상치 있을 때만. 없으면 "특이사항 없음".

사용: python3 src/report_agent.py [--brand BRAND_A] [--week 2026-W30] [--no-dispatch]
"""
import argparse
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import DATA, OUT
from adapters import sheets, slides, drive, slack

FORBIDDEN = ["때문입니다", "때문이에요", "때문인", "폭발적", "역대급",
             "확실히", "분명히", "미쳤", "대박", "장담"]

WOW_THRESHOLD = 40.0        # 전주 대비 ±40%
CONCENTRATION_THRESHOLD = 50.0  # 상위 1인 점유율 50%

METRIC_LABELS = {"gmv": "매출(GMV)", "impressions": "노출", "saves": "저장",
                 "conversions": "전환", "commission": "커미션"}


# ── collector ──────────────────────────────────────────────

def collector(rows, brand, week):
    """해당 브랜드·주차 집계. 계산만 하고 해석하지 않는다."""
    sel = [r for r in rows if r["brand_id"] == brand and r["week"] == week]
    if not sel:
        return None
    totals = {k: sum(r[k] for r in sel)
              for k in ("impressions", "saves", "conversions", "gmv", "commission")}
    creators = {}
    for r in sel:
        creators.setdefault(r["creator_handle"], 0)
        creators[r["creator_handle"]] += r["gmv"]
    ranked = sorted(creators.items(), key=lambda x: -x[1])
    return {
        "brand": brand, "week": week, "totals": totals,
        "roas": round(totals["gmv"] / totals["commission"], 1) if totals["commission"] else 0,
        "conv_rate": round(totals["conversions"] / totals["impressions"] * 100, 2)
                     if totals["impressions"] else 0,
        "creators": [{"handle": h, "gmv": g, "share": round(g / totals["gmv"] * 100, 1)}
                     for h, g in ranked],
    }


# ── analyst ────────────────────────────────────────────────

def analyst(cur, prev):
    """전주 대비 변화 + 이상치 탐지. 원인 단정 금지 — 후보만 제시."""
    deltas = {}
    anomalies = []
    if prev:
        for k in ("gmv", "impressions", "saves", "conversions"):
            p, c = prev["totals"][k], cur["totals"][k]
            deltas[k] = round((c - p) / p * 100, 1) if p else None
        for k, d in deltas.items():
            if d is not None and abs(d) >= WOW_THRESHOLD:
                direction = "증가" if d > 0 else "감소"
                anomalies.append({
                    "kind": f"wow_{k}", "confidence": "high",
                    "fact": f"{METRIC_LABELS[k]} 전주 대비 {d:+.1f}% {direction}",
                })
        di, dc = deltas.get("impressions"), deltas.get("conversions")
        if di is not None and dc is not None and di >= WOW_THRESHOLD and dc <= 0:
            anomalies.append({
                "kind": "impr_up_conv_down", "confidence": "mid",
                "fact": f"노출은 {di:+.1f}% 증가했는데 전환은 {dc:+.1f}% — 전환이 따라오지 않음",
            })
    top = cur["creators"][0] if cur["creators"] else None
    if top and top["share"] > CONCENTRATION_THRESHOLD:
        anomalies.append({
            "kind": "creator_concentration", "confidence": "high",
            "fact": f"{top['handle']} 1인이 브랜드 매출의 {top['share']}% — 의존도 높음",
        })
    return {"deltas": deltas, "anomalies": anomalies}


# ── writer ─────────────────────────────────────────────────

SUGGESTIONS = {
    "creator_concentration": "상위 1인 의존을 낮추기 위해 차상위 크리에이터 2~3인 추가 시딩을 제안합니다",
    "impr_up_conv_down": "노출 대비 전환이 따라오지 않습니다 — 랜딩 링크·가격·품절 여부 점검을 제안합니다",
    "_wow_down": "하락 폭이 큰 크리에이터 순으로 콘텐츠 게시 여부 확인을 제안합니다",
    "_wow_up": "상승 구간의 콘텐츠 포맷을 파악해 다른 크리에이터로 확산을 제안합니다",
}


class Ledger:
    """writer 가 기입한 숫자를 기록. reviewer 가 미등록 숫자(추정치 생성)를 검출."""

    def __init__(self):
        self.tokens = set()

    def money(self, v):
        s = f"{v:,}"
        self.tokens.add(s)
        return s + "원"

    def num(self, v):
        s = f"{v:,}" if isinstance(v, int) else f"{v}"
        self.tokens.add(s.lstrip("+-"))
        return s

    def pct(self, v, signed=True):
        s = f"{v:+.1f}" if signed else f"{v:.1f}"
        self.tokens.add(s.lstrip("+-"))
        return s + "%"


def writer(cur, prev, analysis, ledger):
    b, w = cur["brand"], cur["week"]
    t = cur["totals"]
    d = analysis["deltas"]
    lines = [f"# {b} 주간 리포트 — {w}", ""]

    # 1. 한 줄 요약
    if d.get("gmv") is not None:
        word = "증가했습니다" if d["gmv"] > 0 else ("감소했습니다" if d["gmv"] < 0 else "유지됐습니다")
        lines.append(f"**요약**: 이번 주 매출은 {ledger.money(t['gmv'])}, 전주 대비 {ledger.pct(d['gmv'])} {word}.")
    else:
        lines.append(f"**요약**: 이번 주 매출은 {ledger.money(t['gmv'])} (비교할 전주 데이터 없음).")
    lines.append("")

    # 2. 핵심 지표 표
    lines.append("| 지표 | 이번 주 | 전주 대비 |")
    lines.append("|---|---:|---:|")
    for k in ("gmv", "impressions", "saves", "conversions"):
        delta = ledger.pct(d[k]) if d.get(k) is not None else "—"
        val = ledger.money(t[k]) if k == "gmv" else ledger.num(t[k])
        lines.append(f"| {METRIC_LABELS[k]} | {val} | {delta} |")
    lines.append(f"| ROAS | {ledger.num(cur['roas'])} | — |")
    lines.append(f"| 전환율 | {ledger.pct(cur['conv_rate'], signed=False)} | — |")
    lines.append("")

    # 3. 크리에이터 TOP 3
    lines.append("## 크리에이터 TOP 3")
    for i, c in enumerate(cur["creators"][:3], 1):
        comment = f"브랜드 매출의 {ledger.pct(c['share'], signed=False)} 기여"
        lines.append(f"{i}. {c['handle']} — {ledger.money(c['gmv'])} ({comment})")
    lines.append("")

    # 4. 주목 사항 (이상치 있을 때만)
    lines.append("## 주목 사항")
    if analysis["anomalies"]:
        for a in analysis["anomalies"]:
            lines.append(f"- {a['fact']} `confidence: {a['confidence']}`")
        lines.append("- 위 항목은 수치상 사실이며, 원인은 담당자 확인이 필요합니다")
    else:
        lines.append("- 특이사항 없음")
    lines.append("")

    # 5. 다음 주 제안
    lines.append("## 다음 주 제안")
    picked = []
    for a in analysis["anomalies"]:
        key = a["kind"]
        if key not in SUGGESTIONS:
            key = "_wow_down" if key.startswith("wow_") and "-" in a["fact"] else "_wow_up" \
                if key.startswith("wow_") else None
        if key and SUGGESTIONS.get(key) and SUGGESTIONS[key] not in picked:
            picked.append(SUGGESTIONS[key])
    for s in picked[:2] or ["현행 유지 — 다음 주 지표 재확인"]:
        lines.append(f"- {s}")
    lines.append("")
    return "\n".join(lines)


# ── reviewer (독립 검수) ────────────────────────────────────

NUM_RE = re.compile(r"\d[\d,]*\.?\d*")


def report_reviewer(md, ledger, week):
    """금지 표현 + ledger 미등록 숫자(= 근거 없는 수치) 검출."""
    issues = []
    for phrase in FORBIDDEN:
        if phrase in md:
            issues.append(f"금지 표현 사용: '{phrase}'")
    whitelist = set(re.findall(r"\d+", week)) | {"1", "2", "3"}
    for line in md.splitlines():
        if line.startswith("![") or "mock://" in line or ".png" in line:
            continue
        line = re.sub(r"@\S+", "", line)  # 크리에이터 핸들의 숫자는 수치가 아님
        for tok in NUM_RE.findall(line):
            tok = tok.rstrip(".")
            if tok in whitelist or tok in ledger.tokens:
                continue
            issues.append(f"근거 미등록 숫자: {tok} (collector 출력에 없는 수치)")
    return issues


# ── chart-maker ────────────────────────────────────────────

def chart_maker(rows, brand, week):
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        return None
    weeks = sorted({r["week"] for r in rows if r["brand_id"] == brand})
    gmv = [sum(r["gmv"] for r in rows if r["brand_id"] == brand and r["week"] == wk) / 1e6
           for wk in weeks]
    fig, ax = plt.subplots(figsize=(6, 3))
    ax.plot([wk.split("-")[1] for wk in weeks], gmv, marker="o")
    ax.set_title(f"{brand} weekly GMV (M KRW)")
    ax.set_ylabel("GMV (M)")
    ax.grid(alpha=0.3)
    path = os.path.join(OUT, "report", f"{brand}_{week}.png")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    fig.tight_layout()
    fig.savefig(path)
    plt.close(fig)
    return path


# ── orchestrator ───────────────────────────────────────────

def prev_week(rows, brand, week):
    weeks = sorted({r["week"] for r in rows if r["brand_id"] == brand})
    idx = weeks.index(week) if week in weeks else -1
    return weeks[idx - 1] if idx > 0 else None


def run(brand, week, rows=None, dispatch=True):
    rows = rows or sheets.read_sales(os.path.join(DATA, "sales.csv"))
    cur = collector(rows, brand, week)
    if cur is None:
        return {"error": f"{brand} {week} 데이터 없음"}
    pw = prev_week(rows, brand, week)
    prev = collector(rows, brand, pw) if pw else None
    analysis = analyst(cur, prev)
    ledger = Ledger()
    md = writer(cur, prev, analysis, ledger)
    issues = report_reviewer(md, ledger, week)
    chart = chart_maker(rows, brand, week)
    if chart:
        md += f"\n![weekly gmv]({os.path.basename(chart)})\n"

    out_md = os.path.join(OUT, "report", f"{brand}_{week}.md")
    result = {"brand": brand, "week": week, "collector": cur, "analysis": analysis,
              "review_issues": issues, "report_path": out_md, "chart": chart}
    if issues:
        # reviewer FLAG → 발송하지 않고 검수 파일로 남긴다 (FLAG 우회 금지)
        slides.create_presentation(out_md, md + "\n\n> ⚠️ reviewer FLAG:\n"
                                   + "\n".join(f"> - {i}" for i in issues))
        result["dispatched"] = False
        return result
    slides.create_presentation(out_md, md)
    if dispatch:
        link = drive.upload(out_md)
        summary_line = md.splitlines()[2] if len(md.splitlines()) > 2 else brand
        slack.send_dm(f"brand-{brand.lower()}", f"{brand} {week} 리포트: {link}\n{summary_line}")
        result["dispatched"] = True
    return result


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--brand")
    ap.add_argument("--week")
    ap.add_argument("--no-dispatch", action="store_true")
    args = ap.parse_args()
    rows = sheets.read_sales(os.path.join(DATA, "sales.csv"))
    brands = [args.brand] if args.brand else sorted({r["brand_id"] for r in rows})
    week = args.week or max(r["week"] for r in rows)
    for b in brands:
        r = run(b, week, rows=rows, dispatch=not args.no_dispatch)
        if "error" in r:
            print(r["error"])
            continue
        n_anom = len(r["analysis"]["anomalies"])
        flag = "" if not r["review_issues"] else f"  ⚠️ reviewer 이슈 {len(r['review_issues'])}건"
        print(f"[{b} {week}] 이상치 {n_anom}건, 발송 {'O' if r.get('dispatched') else 'X'}{flag}")
        print(f"  → {r['report_path']}")


if __name__ == "__main__":
    main()
