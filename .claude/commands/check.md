---
description: 크리에이터 영상의 상품 노출·링크를 자막 텍스트로 검증 (정산 근거)
---
영상 콘텐츠 이행 검증을 실행한다.

1. `python3 src/check_agent.py $ARGUMENTS` 를 실행한다 (video_id 또는 YouTube/TikTok URL)
2. `out/check/{video_id}.md` 결과를 읽고 요약해 보여준다
3. verdict 가 FLAG / NO_TRANSCRIPT 면 `out/check/review_queue.md` 의 사람 확인 항목을 안내한다
4. 자막이 없는 영상은 절대 추측하지 않는다 — "검증 불가" 그대로 전달

근거 없는 검출을 추가하거나 링크를 추론으로 만들지 않는다 (CLAUDE.md 금지 조항).
