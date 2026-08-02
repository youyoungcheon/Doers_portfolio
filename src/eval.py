"""/eval: 정답 라벨 대비 3개 파이프라인 전체 재실행 + 채점 (critic).

원칙 (CLAUDE.md):
- 정답 라벨은 에이전트 컨텍스트에 넣지 않는다. 채점 시에만 로드.
- 결과는 out/eval/{tag}.csv 로 저장, 이전 태그와 비교 출력.

사용:
  python3 src/eval.py --tag v0 --naive     # 완화 매칭(v0) 측정
  python3 src/eval.py --tag v1             # 현행(v1) 측정
  python3 src/eval.py --tag v1 --compare v0
"""
import argparse
import csv
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import OUT, load_json, parse_ts
import check_agent
import report_agent
import ax_intake_agent
from adapters import sheets

TS_TOLERANCE = 15  # 초


# ── /check 채점 ────────────────────────────────────────────

def eval_check(strict=True):
    labels = load_json("data/labels_check.json")["labels"]
    total_expected = matched = 0
    ts_errors = []
    total_detected = false_pos = 0
    quoted = 0
    link_ok_vids = verdict_ok = 0
    silent_total = 0

    for lb in labels:
        result = check_agent.run(lb["video_id"], strict=strict, write_output=False)
        mentions = result["mentions"]
        silent_total += lb.get("silent_exposures", 0)

        exp = lb["expected_segments"]
        total_expected += len(exp)
        used = set()
        for e in exp:
            es = parse_ts(e["start"])
            best = None
            for i, m in enumerate(mentions):
                if i in used or m["brand"] != e["brand"]:
                    continue
                err = abs(m["start"] - es)
                if err <= TS_TOLERANCE and (best is None or err < best[1]):
                    best = (i, err)
            if best:
                used.add(best[0])
                matched += 1
                ts_errors.append(best[1])
        total_detected += len(mentions)
        false_pos += len(mentions) - len(used)
        quoted += sum(1 for m in mentions if m["source"] == "speech")

        n_matched_links = sum(1 for l in result["links"] if l["matched"])
        if n_matched_links == lb["expected_links_matched"]:
            link_ok_vids += 1
        if result["verdict"] == lb["expected_verdict"]:
            verdict_ok += 1

    n = len(labels)
    return {
        "언급 검출률": round(matched / total_expected, 2) if total_expected else 1.0,
        "타임스탬프 평균오차(s)": round(sum(ts_errors) / len(ts_errors), 1) if ts_errors else 0.0,
        "오탐률": round(false_pos / total_detected, 2) if total_detected else 0.0,
        "근거 인용률": round(quoted / total_detected, 2) if total_detected else 1.0,
        "링크 매칭 정확도": round(link_ok_vids / n, 2),
        "판정(verdict) 일치율": round(verdict_ok / n, 2),
        "구조적 미검출(공시, 건)": silent_total,
    }


# ── /report 채점 ───────────────────────────────────────────

def _recompute(rows, brand, week):
    sel = [r for r in rows if r["brand_id"] == brand and r["week"] == week]
    return {k: sum(r[k] for r in sel)
            for k in ("impressions", "saves", "conversions", "gmv", "commission")}


def eval_report():
    labels = load_json("data/labels_report.json")["expected_anomalies"]
    rows = sheets.read_sales(os.path.join("data", "sales.csv"))
    weeks = sorted({r["week"] for r in rows})
    brands = sorted({r["brand_id"] for r in rows})

    num_checks = num_ok = 0
    forbidden_count = 0
    detected_anomalies = set()

    for brand in brands:
        for week in weeks[1:]:  # 전주 비교 가능한 주차만
            res = report_agent.run(brand, week, rows=rows, dispatch=False)
            truth = _recompute(rows, brand, week)
            for k in ("impressions", "saves", "conversions", "gmv"):
                num_checks += 1
                if res["collector"]["totals"][k] == truth[k]:
                    num_ok += 1
            # 리포트 본문 표의 수치도 원본 재계산과 대조 (writer 가 지어낸 숫자 검출)
            with open(res["report_path"], encoding="utf-8") as f:
                md = f.read()
            for label_kr, k in (("매출(GMV)", "gmv"), ("노출", "impressions"),
                                ("저장", "saves"), ("전환", "conversions")):
                for line in md.splitlines():
                    if line.startswith(f"| {label_kr} |"):
                        cell = line.split("|")[2].strip().replace(",", "").replace("원", "")
                        num_checks += 1
                        if cell.isdigit() and int(cell) == truth[k]:
                            num_ok += 1
            forbidden_count += sum(1 for i in res["review_issues"] if "금지 표현" in i)
            for a in res["analysis"]["anomalies"]:
                detected_anomalies.add((brand, week, a["kind"]))

    anomaly_hits = sum(1 for e in labels
                       if (e["brand"], e["week"], e["kind"]) in detected_anomalies)
    return {
        "수치 정확도": round(num_ok / num_checks, 2) if num_checks else 1.0,
        "이상치 검출": f"{anomaly_hits}/{len(labels)}",
        "금지·단정 표현(건)": forbidden_count,
    }


# ── /ax-intake 채점 ────────────────────────────────────────

def eval_intake(strict=True):
    labels = {l["id"]: l for l in load_json("data/labels_intake.json")["labels"]}
    results = ax_intake_agent.run(strict=strict, write_output=False)
    n = len(results)
    type_ok = sum(1 for r in results if r["type"] == labels[r["id"]]["expected_type"])
    route_ok = sum(1 for r in results if r["route"] == labels[r["id"]]["expected_route"])
    should_ask = [r for r in results if labels[r["id"]]["should_ask_back"]]
    ask_recall = sum(1 for r in should_ask if r["route"] == "ask_back" and r["questions"])
    return {
        "유형 분류 정확도": round(type_ok / n, 2),
        "라우팅 정확도": round(route_ok / n, 2),
        "되물음 적정성": f"{ask_recall}/{len(should_ask)}",
    }


# ── 저장/비교 ──────────────────────────────────────────────

def save(tag, metrics):
    path = os.path.join(OUT, "eval", f"{tag}.csv")
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["section", "metric", "value"])
        for section, ms in metrics.items():
            for k, v in ms.items():
                w.writerow([section, k, v])
    return path


def load_tag(tag):
    path = os.path.join(OUT, "eval", f"{tag}.csv")
    if not os.path.exists(path):
        return None
    out = {}
    with open(path, encoding="utf-8") as f:
        for row in csv.DictReader(f):
            out[(row["section"], row["metric"])] = row["value"]
    return out


def print_table(tag, metrics, compare_tag=None):
    base = load_tag(compare_tag) if compare_tag else None
    header = f"{'':28s} {tag:>8s}"
    if base:
        header = f"{'':28s} {compare_tag:>8s} {tag:>8s} {'Δ':>8s}"
    print(header)
    for section, ms in metrics.items():
        print(section)
        for k, v in ms.items():
            if base:
                b = base.get((section, k), "—")
                delta = ""
                try:
                    delta = f"{float(v) - float(b):+.2f}"
                except (TypeError, ValueError):
                    delta = ""
                print(f"  {k:26s} {b:>8s} {str(v):>8s} {delta:>8s}")
            else:
                print(f"  {k:26s} {str(v):>8s}")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--tag", required=True)
    ap.add_argument("--naive", action="store_true", help="v0 완화 매칭으로 측정")
    ap.add_argument("--compare", help="비교할 이전 태그")
    args = ap.parse_args()
    strict = not args.naive

    metrics = {
        "check": eval_check(strict=strict),
        "report": eval_report(),
        "intake": eval_intake(strict=strict),
    }
    path = save(args.tag, metrics)
    print_table(args.tag, metrics, args.compare)
    print(f"\nsaved → {path}")


if __name__ == "__main__":
    main()
