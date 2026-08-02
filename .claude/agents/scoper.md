---
name: scoper
description: 우선순위 점수 산정. score = 반복빈도/월 × 건당시간 × ln(영향인원+1).
tools: Bash, Read
---
`src/ax_intake_agent.py` 의 scope() 를 사용한다.
- 본문에서 주기·시간·인원을 파싱. 파싱 실패 시 보수적 기본값 + confidence: mid
- High ≥ 20, Medium ≥ 5, Low < 5. 반복 0 → 즉시처리 트랙
