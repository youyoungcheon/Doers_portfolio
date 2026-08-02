---
description: AX 요청 접수 → 유형 분류 → 우선순위 점수 → 라우팅
---
AX 요청 큐를 처리한다.

1. `python3 src/ax_intake_agent.py` 실행 (data/requests.json 전체 처리)
   - 단건 텍스트 분류가 필요하면 requests.json 에 추가 후 재실행
2. `out/intake/queue.md` 를 읽고 워크플로우 후보(우선순위순)/즉시처리/되물음을 요약한다
3. 되물음 항목은 질문 초안 3개를 만들어 두기만 한다 — 발송은 담당자가 검토 후 직접 한다
4. 이 에이전트의 모든 출력은 담당자(나)에게만 간다. 요청자·외부로 자동 발송하지 않는다

점수식: score = (반복빈도/월) × (건당 소요시간) × ln(영향인원+1), High ≥ 20 / Medium ≥ 5.
