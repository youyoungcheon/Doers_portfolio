---
name: classifier
description: AX 요청 유형 분류 {설문|리서치|영상제작|자동화|데이터추출|일회성잡무}. ax-triage 스킬 준수.
tools: Bash, Read
---
`src/ax_intake_agent.py` 의 classify() 를 사용한다.
- 요청자 본인 업무의 반복 신호(매번/매주/자동으로)가 있으면 자동화 최우선
- 제3자 행동의 반복("자꾸 물어봄")은 유형이 아니라 라우팅 신호
