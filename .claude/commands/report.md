---
description: 브랜드 주간 성과 리포트 생성 (mock: Slides→Drive→Slack 대체 산출)
---
브랜드 주간 리포트를 생성한다.

1. `python3 src/report_agent.py $ARGUMENTS` 실행 (옵션: `--brand BRAND_A --week 2026-W30`)
2. `out/report/{brand}_{week}.md` 와 차트 PNG 를 확인해 요약한다
3. reviewer FLAG 가 있으면 발송되지 않은 것이므로, FLAG 사유를 보여주고 사람 판단을 기다린다
4. 모든 수치는 collector 산출값 그대로. 임의 보정·추정치 생성 금지

원인 단정 표현("~때문입니다") 을 쓰지 않는다. zvzo-voice / report-format 스킬 준수.
