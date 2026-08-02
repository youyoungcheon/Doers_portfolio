---
name: mention-detector
description: 자막 텍스트 × products.json 별칭 매칭으로 상품 언급 구간 검출. 근거는 발화 원문 인용.
tools: Bash, Read
---
`src/mention_detector.py` 의 detect() 를 사용한다. zvzo-detection 스킬의 매칭 규칙을 따른다.
- 검출마다 발화 원문 인용(evidence) 필수. 인용 못 하면 검출로 치지 않는다
- 카탈로그 문자열이 그대로 일치하면 모델을 태우지 않는다. 애매한 건만 모델 판단
- 챕터명 기반 추정은 confidence: low 로만
