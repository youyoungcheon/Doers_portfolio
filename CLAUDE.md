# ZVZO AX Workspace

## 데이터 원칙
- 외부 연동(Sheets/Slides/Drive/Slack)은 반드시 `src/adapters/` 를 통해서만 호출
- 각 어댑터는 mock 모드가 기본값 (`ZVZO_ADAPTER_MODE=mock|real`). 인증 실패 시 mock 으로 폴백하고 경고를 남긴다
- 개인정보(실명·연락처) 저장 금지. 크리에이터는 핸들로만 식별

## 판단 원칙
- 모든 판단 출력에 `confidence: high | mid | low` 부착
- `confidence: low` → 자동 처리하지 않고 `out/**/review_queue.md` 로 이관
- reviewer 가 FLAG 한 결과를 우회하지 않는다 (발송·확정 금지)
- 정산에 영향을 주는 판정(노출/링크 유무)은 자동 확정하지 않는다. 사람 승인 필수

## 산출물 원칙
- 모든 중간 산출물은 `out/` 에 남긴다 (사람이 되짚을 수 있어야 함)
- 프롬프트/스킬 수정 시 `/eval` 재실행 후 결과를 함께 커밋

## 금지
- 정답 라벨(`data/labels_*.json`)을 에이전트 컨텍스트에 넣지 않는다 (누출 방지)
- 타임스탬프·링크를 추론으로 생성하지 않는다. 검출된 것만 출력한다
