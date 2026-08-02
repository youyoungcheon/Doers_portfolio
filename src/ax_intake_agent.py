"""/ax-intake 파이프라인: classifier → scoper → estimator → router.

우선순위 점수 (설계서):
  score = (반복빈도/월) × (건당 소요시간h) × ln(영향인원 + 1)
  High ≥ 20, Medium ≥ 5, Low < 5. 반복 0 → 즉시처리 트랙.

strict=True (v1, ax-triage 스킬 규칙):
  - 반복 신호(요청자 본인 업무 기준)가 있으면 '자동화' 최우선
  - '자꾸/계속'(제3자 행동)은 유형 신호가 아니라 반복 수요 신호 → 라우팅에만 반영
  - 되물음 조건: 무맥락 짧은 요청 / '개선 필요' 류 방향만 있음 / 기준·범위 불명확
strict=False (v0): 키워드 첫 매칭, 되물음 없음 (비교 측정용)

사용: python3 src/ax_intake_agent.py [--v0] [--json]
"""
import argparse
import json
import math
import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from common import OUT, load_json, save_text
from adapters import sheets

AUTOMATION_SIGNALS = ["매번", "매주", "매일", "격주", "분기마다", "매달", "월마다",
                      "반복", "자동으로", "자동화", "주에 한", "하루 "]
RECURRENCE_DEMAND = AUTOMATION_SIGNALS + ["자꾸", "계속"]
ARTIFACT_KW = ["영상", "시안", "로고", "슬라이드", "현수막", "배너", "디자인", "포스터"]
SURVEY_KW = ["설문", "만족도", "의견 모"]
RESEARCH_KW = ["알아봐", "리서치", "사례", "찾아봐", "경쟁사"]
EXTRACT_KW = ["뽑아", "정리", "목록", "추출", "리스트"]

TYPES = ["설문", "리서치", "영상제작", "자동화", "데이터추출", "일회성잡무"]

KOR_NUM = {"한": 1, "두": 2, "세": 3, "네": 4, "다섯": 5, "여섯": 6}


def _hit(text, keywords):
    return any(k in text for k in keywords)


# ── classifier ─────────────────────────────────────────────

def classify(text, strict=True):
    if strict:
        if _hit(text, AUTOMATION_SIGNALS):
            return "자동화"
        if _hit(text, ARTIFACT_KW):
            return "영상제작"
        if _hit(text, SURVEY_KW):
            return "설문"
        if _hit(text, RESEARCH_KW):
            return "리서치"
        if _hit(text, EXTRACT_KW):
            return "데이터추출"
        return "일회성잡무"
    # v0 (naive): 고정 순서 첫 매칭, 신호 우선순위 없음
    if _hit(text, SURVEY_KW + ["물어보"]):
        return "설문"
    if _hit(text, RESEARCH_KW):
        return "리서치"
    if _hit(text, EXTRACT_KW):
        return "데이터추출"
    if _hit(text, ARTIFACT_KW + ["만들어"]):
        return "영상제작"
    if _hit(text, AUTOMATION_SIGNALS):
        return "자동화"
    return "일회성잡무"


# ── scoper ─────────────────────────────────────────────────

def _freq_per_month(text):
    m = re.search(r"주에\s*(\d+)\s*건", text)
    if m:
        return int(m.group(1)) * 4.3
    m = re.search(r"하루\s*(\d+)\s*건", text)
    if m:
        return int(m.group(1)) * 30
    for kw, f in (("매일", 30), ("매주", 4.3), ("격주", 2), ("매달", 1),
                  ("월마다", 1), ("분기마다", 0.33)):
        if kw in text:
            return f
    if _hit(text, ["매번", "반복", "자꾸", "계속", "자동"]):
        return 8  # 반복은 확실한데 주기 미상 → 보수적 기본값
    return 0


def _persons(text):
    m = re.search(r"(\d+)\s*명", text)
    if m:
        return int(m.group(1))
    for k, v in KOR_NUM.items():
        if f"{k} 명" in text or f"{k}명" in text:
            return v
    return 1


def _hours_per_case(text):
    persons = _persons(text)
    m = re.search(r"(\d+(?:\.\d+)?)\s*시간", text)
    if m:
        return float(m.group(1)) * persons
    m = re.search(r"(\d+)\s*분", text)
    if m:
        return int(m.group(1)) / 60 * persons
    if "반나절" in text:
        return 4 * persons
    m = re.search(r"(\d+)\s*개", text)
    if m and int(m.group(1)) >= 50:
        return max(0.5, int(m.group(1)) / 100)  # 대량 반복 작업 근사
    return 0.5


def _impact(text):
    p = _persons(text)
    if "팀 전체" in text:
        return 10
    return max(p, 2)


def scope(text):
    freq = _freq_per_month(text)
    hours = _hours_per_case(text)
    impact = _impact(text)
    score = round(freq * hours * math.log(impact + 1), 1)
    priority = "High" if score >= 20 else ("Medium" if score >= 5 else "Low")
    confidence = "high" if re.search(r"\d", text) or _hit(text, ["매주", "매일"]) else "mid"
    return {"score": score, "freq_per_month": round(freq, 1), "hours_per_case": round(hours, 2),
            "impact": impact, "priority": priority, "confidence": confidence}


# ── estimator ──────────────────────────────────────────────

def estimate(text, req_type):
    if _hit(text, ["시스템", "연동"]):
        return {"feasible_24h": False,
                "minimal_scope": "외부 시스템 연동 제외한 수동 절차 정리본부터 (범위 축소 제안)"}
    scopes = {
        "자동화": "샘플 10건으로 동작하는 v0 스크립트 + 결과 검증 시트",
        "데이터추출": "1회분 추출 결과 + 재실행 가능한 스크립트",
        "설문": "문항 초안 + 폼 생성 + 결과 자동 집계 시트",
        "리서치": "출처 명시된 1페이지 요약",
        "영상제작": "시안 1종 초안 (피드백 1회 반영)",
        "일회성잡무": "요청 범위 그대로",
    }
    return {"feasible_24h": True, "minimal_scope": scopes.get(req_type, "요청 범위 그대로")}


# ── router ─────────────────────────────────────────────────

ASK_TEMPLATES = {
    "freq": "이 작업은 얼마나 자주, 언제 발생하나요? (매주/매일/비정기)",
    "cost": "지금은 몇 명이 건당 얼마나 시간을 쓰고 있나요?",
    "done": "결과물이 어떤 상태면 '완료'인가요? (예시 1건 주시면 가장 좋습니다)",
}


def needs_ask_back(text, req_type, strict=True):
    if not strict:
        return False
    matched_any = req_type != "일회성잡무" or _hit(text, EXTRACT_KW + ARTIFACT_KW)
    if len(text) < 20 and not matched_any:
        return True  # 무맥락 짧은 요청
    if "개선" in text and not _hit(text, ARTIFACT_KW + EXTRACT_KW + AUTOMATION_SIGNALS[:9]):
        return True  # 방향만 있고 작업이 없음
    if "기준" in text and _hit(text, ["문서", "만들"]):
        return True  # 범위·성공 기준 불명확
    return False


def make_questions(text):
    qs = []
    if _freq_per_month(text) == 0:
        qs.append(ASK_TEMPLATES["freq"])
    if not re.search(r"\d+\s*(시간|분)", text) and "반나절" not in text:
        qs.append(ASK_TEMPLATES["cost"])
    qs.append(ASK_TEMPLATES["done"])
    return qs[:3]


def route(text, req_type, scoped, strict=True):
    if needs_ask_back(text, req_type, strict):
        return "ask_back"
    if req_type == "자동화":
        return "workflow"
    if strict and _hit(text, RECURRENCE_DEMAND):
        return "workflow"  # 유형은 달라도 반복 수요가 있으면 워크플로우 후보
    return "immediate"


# ── orchestrator ───────────────────────────────────────────

def process(req, strict=True):
    text = req["text"]
    req_type = classify(text, strict)
    scoped = scope(text)
    routed = route(text, req_type, scoped, strict)
    est = None if routed == "ask_back" else estimate(text, req_type)
    return {
        "id": req["id"], "text": text, "type": req_type, "route": routed,
        **scoped,
        "feasible_24h": est["feasible_24h"] if est else None,
        "minimal_scope": est["minimal_scope"] if est else None,
        "questions": make_questions(text) if routed == "ask_back" else [],
    }


def run(strict=True, write_output=True):
    requests = load_json("data/requests.json")["requests"]
    results = [process(r, strict) for r in requests]
    if write_output:
        write_queue(results)
    return results


def write_queue(results):
    by_route = {"workflow": [], "immediate": [], "ask_back": []}
    for r in results:
        by_route[r["route"]].append(r)
    by_route["workflow"].sort(key=lambda r: -r["score"])

    lines = ["# AX 요청 큐", ""]
    lines.append("## 워크플로우 후보 (우선순위순)")
    lines.append("| 순위 | ID | 유형 | 우선순위 | score | 월 반복 | 건당 시간 | 24h v0 | 최소 범위 |")
    lines.append("|---|---|---|---|---:|---:|---:|---|---|")
    for i, r in enumerate(by_route["workflow"], 1):
        lines.append(f"| {i} | {r['id']} | {r['type']} | {r['priority']} | {r['score']} "
                     f"| {r['freq_per_month']} | {r['hours_per_case']}h "
                     f"| {'가능' if r['feasible_24h'] else '분할 필요'} | {r['minimal_scope']} |")
    lines.append("")
    lines.append("## 즉시처리 트랙")
    for r in by_route["immediate"]:
        lines.append(f"- {r['id']} [{r['type']}] {r['text'][:40]}…")
    lines.append("")
    lines.append("## 되물음 (정보 부족 — 질문 초안. 담당자 검토 후 직접 발송)")
    for r in by_route["ask_back"]:
        lines.append(f"- {r['id']}: {r['text'][:40]}")
        for q in r["questions"]:
            lines.append(f"  - Q. {q}")
    lines.append("")
    save_text(os.path.join(OUT, "intake", "queue.md"), "\n".join(lines))

    header = ["id", "type", "route", "priority", "score", "freq_per_month",
              "hours_per_case", "impact", "confidence"]
    rows = [[r[h] for h in header] for r in results]
    sheets.write_rows("intake/queue", header, rows)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--v0", action="store_true")
    ap.add_argument("--json", action="store_true")
    args = ap.parse_args()
    results = run(strict=not args.v0)
    if args.json:
        print(json.dumps(results, ensure_ascii=False, indent=2))
    else:
        counts = {}
        for r in results:
            counts[r["route"]] = counts.get(r["route"], 0) + 1
        print(f"요청 {len(results)}건 → 워크플로우 {counts.get('workflow', 0)} / "
              f"즉시 {counts.get('immediate', 0)} / 되물음 {counts.get('ask_back', 0)}")
        print(f"  → {os.path.join(OUT, 'intake', 'queue.md')}")


if __name__ == "__main__":
    main()
