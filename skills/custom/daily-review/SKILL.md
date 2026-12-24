---
name: daily-review
description: Slack·채팅에 “오늘의 잡상”, “데일리 잡상”, “오늘 회고”, “데일리 회고” 또는 날짜가 붙은 하루 경험·생각이 들어오거나 21시 데일리 리뷰 크론이 실행될 때, 회고를 7단계로 끝까지 마감한다. 확정된 회고의 카드만 요청하면 카드 제작과 검수만 수행한다.
---

# 데일리 회고 마감

**한 줄 계약:** 본문을 쓰는 것은 1단계일 뿐이다. 아래 7단계가 파일로 확인될 때까지 끝내지 않는다.
세부 규칙은 [details.md](references/details.md), 카드 조판은 [card_layout.md](references/card_layout.md), 문장은 `WRITING.md`가 소유한다. 여기에 복제하지 않는다.

## 종료 조건 (모델 기억이 아니라 스크립트가 판정)

```
python3 /home/ubuntu/workspace/knowledge-lab/source/openclaw-system/scripts/reviews/closeout_next.py [YYYY-MM-DD]
```

- **시작할 때, 각 단계를 마칠 때마다 실행한다.** 출력의 `next`가 지금 할 일이다.
- `next`가 `DONE`일 때만 끝낸다. 그 전에 요약·본문만 보내고 멈추지 않는다.
- 막힌 단계는 `미완료`와 사유를 회고 `운영 처리`에 적고 다음 단계로 간다. 성공처럼 쓰지 않는다.
- 이 실행이 이미 끝낸 단계는 다시 하지 않는다(중복 전달 금지). 스크립트의 `done`이 기준이다.

## 입력 수집 (먼저, 짧게)

1. **Git 당일 메모** — `shdkej.github.io` origin/master의 `content/YYYY-MM.md` `## MM-DD` 절. **핵심 흐름(시간순 사건)에는 넣지 않는다.** 회고의 내용 근거(개인 영수증 품목·오늘의 메모·문서 반영·Threads 소재)로만 쓴다. 시각이 없으니 시각을 만들지 않고, `시각 미기재`·`Git 메모` 같은 라벨도 본문에 쓰지 않는다.
2. **사용자 발화** — `sessions_list`로 후보 세션을 찾고 세션마다 최근 메시지를 **여러 개**(예: 30개) 읽는다. 마지막 메시지 1개로 판단하지 않는다. `role=user`이고 `provenance`가 내부 시스템이 아닌 KST 당일 발화만 사용자 사건으로 쓴다.
3. **크론·자동화 결과** (`automation-result`, 크론 전달) — 사용자 발화와 섞지 않는다. 본문 끝에 `오늘 돌아간 작업` 한 줄로만 요약한다.
4. **Drive diary** — `gog`로 해당 월 파일의 `## MM-DD` `일일 세션 요약`. 실패하면 `운영 처리`에 사유를 적고 지어내지 않는다.
5. **서버 작업 세션** — `TZ=Asia/Seoul python3 /home/ubuntu/workspace/prompt-archive/scripts/daily-sessions.py YYYY-MM-DD`. 괄호 안의 시각·구간이 사용자가 실제로 대화한 시간이다. 핵심 흐름의 사건 근거로도 쓴다.
6. **시간 비중** — 카드의 24시간 타임라인에 쓰도록, 2번은 그 주제의 사용자 발화 시각을 모두, 4·5번은 `HH:MM~HH:MM` 구간을 그대로 옮긴다. 형식은 card_layout.md §3이 소유한다.
7. **핵심 흐름은 사용자 발화·Drive diary·서버 작업 세션의 시각이 확인된 사건만** 쓴다. 사건이 없으면 핵심 흐름 항목을 억지로 채우지 말고 `확인된 대화 기록이 없어요` 한 줄과 확인한 소스를 쓴 뒤, Git 메모 기반 개인 영수증으로 이어간다.

## 7단계 (순서 고정, 상세는 details.md)

| # | 단계 | 완료 증거 (스크립트가 확인) |
|---|---|---|
| 1 | 회고 파일 `data/daily-reviews/YYYY-MM-DD-review.md` — 원문 근거 + 개인 영수증 본문 | 파일 존재 |
| 2 | `문서 반영 내역` + `## 항목별 연결 문서` — 잡상을 의미 단위로 분류해 정본에 반영, 재조회 | 두 절 존재 |
| 3 | 영수증 + 24시간 세로 타임라인(A·B·C 비중)을 합친 카드 PNG 한 장 1080×1350 — `render_daily_card.py`로 렌더 | `~/.openclaw/workspace/outputs/managed/날짜/daily-receipt/`, PASS |
| 4 | `회고` 캘린더에만 다음 날 21:00–23:59 명언(최근 30일 중복 금지, 출처 검증), 재조회 | `캘린더 재조회` 기록 |
| 5 | Threads 후보 1개(`WRITING.md` 「데일리 리뷰 초안: 에세이 형식」) → `threads_gate.py` 통과 또는 생략 사유. Slack 스레드 답글로만, 공개 발행 금지 | gate 기록 |
| 6 | Slack 전달 — 원 스레드에 본문 텍스트, 같은 스레드에 PNG `upload-file` 한 번, 스레드 재조회로 PNG 1장 확인 | `마감 검증: PASS` |
| 7 | KL 커밋 `Daily review closeout YYYY-MM-DD` → pull --rebase → push → HEAD=origin/main | origin/main에 커밋 |

## 본문 형식 (낮은 모델용 고정틀)

- 전체 1,200자 이내, `YYYY.MM.DD` 제목, `**오늘의 핵심 흐름**` → `**내일 확인할 것**`(근거 있을 때만) → `**복습 질문**`(due·중복 없을 때만) → 개인 영수증 → `기록 정리`(실제 변화가 있을 때만).
- 핵심 흐름 항목은 `• HH:MM — 사건` 형식, 시각이 확인된 대화·diary·서버 작업 사건만, 최대 8개. 시각을 모르는 항목은 생략한다(Git 메모로 대체하지 않는다).
- Git 메모 내용은 `개인 영수증`(품목·오늘의 메모·합계)과 회고 파일에 담는다.
- 사용자가 말하지 않은 감정·성취·수치·내일 계획을 만들지 않는다. 아이디어를 실행 요청이나 확정 결정으로 바꾸지 않는다.
- 내부 도구·경로·ID·채널명·전달 상태는 본문에 쓰지 않는다. `운영 처리`에만 쓴다.

## 하지 않는 것

기본·일반 캘린더 수정, 공개 위키·Threads 발행, Telegram 발송, 다른 날짜 산출물 덮어쓰기, force-push.
카드만 요청받았으면 [card_layout.md](references/card_layout.md)만 적용하고 캘린더·Spaced·Threads·전달로 넓히지 않는다.
