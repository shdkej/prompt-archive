# SNS 대시보드·Clef 연동 설계

상태: 수집 소재의 원문 첫 줄 점검은 구현했다(2026-12-25). 아래 2단계 검사 칸은 설계만 있다.

## 지금 구조

- `sns.aws.shdkej.com` (space `infra-aws-static-sites/sites/sns`): 남의 Threads·Instagram 소재를 채택·보류·패스로 판별
- `services/sns-triage-api`: `POST /api/clef`가 `_evaluate_clef`로 `choice` 질문 묶음을 `@cf/cloudflare/clef`에 보낸다. 오너 PIN 필요, 한 번에 10건
- Clef의 `hook`은 유형 분류(반전·수치·리스트·질문서사·비주얼·DM유도)이고 품질 점수가 아니다

## 원칙

- 후킹 점수와 Clef의 적합도·훅 유형은 따로 표시하고 합치지 않는다.
- 일일 수집 뒤 `sites/sns/scripts/score-hooks.py`가 새 소재의 원문 첫 줄을 점검해 `items.json`의 `hook_check`에 붙인다(2026-12-25 사용자 요청으로 구현). Clef가 아니라 구독형 Codex CLI를 써서 무료 한도를 쓰지 않는다. 글 1건당 1회 호출하고 점수는 코드가 계산한다.
- 이 점수는 다듬기용 표시다. 정렬·채택·게시 판단에 쓰지 않는다. 첫 줄만 보므로 `보류`는 본문 근거를 확인하라는 뜻이다.
- 내 문장 검사(아래 2단계)는 사용자가 누를 때만 호출한다.
- Clef 재훈련과 자동 게시는 범위 밖이다.

## 1단계: 코드 없이

대시보드에서 채택한 소재의 메모를 보고 내 첫 문장 후보를 써서 `hook-check` 스킬에 넣는다. 지금 바로 쓸 수 있다.

## 2단계: 검사 칸 (구현 전 승인 필요 없음, 배포는 별도 이슈)

채택 소재 모달에 `첫 문장 검사` 입력칸을 두고 `POST /api/hook-check`를 추가한다.

```
요청 (헤더 x-owner-pin)
{ "text": "...", "platform": "threads", "topic": "...", "audience": "...", "body": "(선택)" }

응답
{ "ok": true, "source": "clef", "rubric_version": 1,
  "items": { "target": 25, "benefit": 10, "curiosity": 20, "specificity": 7.5, "clarity": 10, "platform": 5 },
  "score": 77.5, "verdict": "수정", "hold_reason": null, "hook_type": "질문·공감서사" }
```

- `_evaluate_clef`는 저장된 소재용이라 재사용하지 않는다. `_clef_post`만 쓰고 질문 묶음과 응답 매핑은 새 함수로 만든다.
- 채점표 6항목을 각각 `full|half|zero` 선택 질문으로, 보류 게이트를 `ok|hold` 질문으로 보낸다. 합산과 판정은 Lambda 코드가 한다.
- 같은 입력과 채점표 버전은 해시로 캐시한다. 하루 호출 상한을 둔다.
- Clef 실패·한도 초과 때는 점수를 만들지 않고 `검사 실패 — 스킬로 검사`를 보여준다.
- 검사 결과는 Notion 소재 속성에 쓰지 않는다(남의 소재와 내 문장을 섞지 않는다).

## 2단계에 들어가는 조건

1. 같은 문장 16건을 Clef 질문으로 두 번 채점해 판정(후보·수정·재작성)이 13건 이상 같다. 2026-12-25의 에이전트 채점은 8건만 같았다.
2. 새 게시물 10건 이상의 7일 조회수와 대조해 점수가 고칠 곳을 고르는 데 쓸모 있다고 사용자가 판단한다.

하나라도 못 넘으면 1단계에 머문다.
