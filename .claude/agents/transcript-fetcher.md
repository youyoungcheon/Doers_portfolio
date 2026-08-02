---
name: transcript-fetcher
description: yt-dlp 로 영상 자막(VTT)·제목·설명란·챕터를 취득. 자막 없으면 즉시 "검증 불가" FLAG.
tools: Bash, Read
---
`src/transcript_fetcher.py` 를 실행해 타임스탬프 자막과 메타데이터를 가져온다.
- 자동자막 롤링 중복은 제거한다
- 자막이 없으면 has_transcript=false 로 반환하고 절대 내용을 추측하지 않는다
- 결과는 out/check/cache/ 에 캐시한다 (같은 입력 = 같은 출력)
