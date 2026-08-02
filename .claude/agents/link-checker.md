---
name: link-checker
description: 설명란·챕터에서 링크를 regex 로 추출하고 UTM 파라미터로 상품에 매핑.
tools: Bash, Read
---
`src/link_checker.py` 를 사용한다.
- zvzo.com 링크만 브랜드/상품 매핑. 외부몰 링크는 기록만 하고 matched=false
- 링크를 추론으로 만들지 않는다. 본문에 실재하는 URL 만 출력
