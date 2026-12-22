---
name: content-feedback-loop
description: 콘텐츠·캠페인의 누적 지표 스냅샷(조회·답글·저장·공유·전환 등)을 기준선·증가분·같은 창 비교로 판독하고, 릴스·틱톡·유튜브 숏츠·슬라이드쇼의 훅·CTA·유지율·댓글 메모까지 묶어 4사분면(SCALE/FIX_CTA/FIX_HOOK/RESET) 진단과 다음 편 변경점 하나로 정리한다. "조회수 어때?", "이 글 반응 분석", "어느 글이 나았어?", "발행 후 피드백", "숏폼 성과 루프", "수치 보고 다음에 뭘 바꿀까" 같은 요청에 쓴다. 추적 설계는 analytics, 매출 기여는 attribution, 실험 설계·유의성은 ab-testing, 영상 제작은 minimal-collection-reels·fixed-shell-shorts·youtube-explainer-motion이 맡는다.
---

# 콘텐츠 피드백 루프 · 지표 판독 (content-feedback-loop)

이미 모은 수치를 일관된 규칙으로 읽고 **다음 콘텐츠에서 바꿀 것 하나**까지 내는 스킬이다. 일반 스냅샷 판독(`readout.py`)과 숏폼·릴스·틱톡·유튜브 숏츠의 4사분면·정성 피드백 루프(`feedback_loop.py`)를 함께 다룬다. 자동 수집·게시·유료 BI 도구는 범위 밖이다. 사람이 화면에서 읽어 기록하는 수동 관측은 포함한다.

**목차** · [경계](#경계) · [절차](#절차) · [입력](#입력) · [판정](#판정) · [콘텐츠 피드백 루프](#콘텐츠-피드백-루프) · [보고](#보고) · [운영](#운영) · [검증](#검증)

## 경계

| 요청 | 이 스킬 | 다른 스킬 |
| --- | --- | --- |
| 모은 스냅샷의 증가분·비교·다음 행동 | ✅ | |
| 무엇을 추적할지, 이벤트·UTM 설계, 계산식 감사 | | `analytics` |
| 어느 채널이 매출을 냈나 | | `attribution` |
| 몇 편으로 어떻게 검증할지, 표본 크기·유의성 | | `ab-testing` |
| 무엇을 쓸지·채널 전략 | | `social`, `content-strategy` |

외부 스킬 경로: `skills/external/marketingskills/skills/<이름>/SKILL.md`.

## 절차

1. **지표 질문 하나**를 먼저 적는다. 예: "같은 형식이면 오후 2시 글이 오전 9시 글보다 게시 24시간 뒤 조회가 높은가?" 질문 없이 숫자부터 보지 않는다.
2. 관측값을 [입력](#입력) 형식 CSV에 한 줄씩 모은다. 원본 근거(파일·캡처 경로)를 `source`에 남긴다.
3. 스크립트를 실행한다.
   ```bash
   python3 <skill-dir>/scripts/readout.py snapshots.csv            # Markdown
   python3 <skill-dir>/scripts/readout.py snapshots.csv --format json --windows 1,24 --min-n 3
   ```
   입력 오류(열 누락·빈 키·시간대 없음·source 없음·같은 시각의 값/화면 충돌·같은 항목의 유형·채널·게시 시각 불일치·음수·NaN)와 잘못된 인자(`--min-n` < 2, 창 ≤ 0)는 exit 2로 멈춘다. 고친 뒤 다시 실행하고, 오류를 무시하고 해석하지 않는다.
4. 출력의 항목별 표·플래그·같은 창 비교를 [판정](#판정) 규칙으로 읽는다.
5. [보고](#보고) 형식으로 쓴다. 다음 행동 하나와 다음 측정 시각은 판정이 보류여도 반드시 쓴다.

스크립트를 쓸 수 없으면 [references/metric-rules.md](references/metric-rules.md)의 규칙대로 손으로 계산하고 "수동 계산"이라고 밝힌다.

## 입력

long 형식 CSV, 한 행 = 한 관측. 필수 열 9개 + 선택 열 `note`:

| 열 | 뜻 |
| --- | --- |
| `item_id` | 자기 게시물·캠페인 ID (타인 핸들·본문 금지) |
| `item_type` | `original` / `reply` 등. 유형이 다르면 서로 비교하지 않는다 |
| `channel` | `threads`, `instagram` 등. 채널이 다르면 서로 비교하지 않는다 |
| `published_at` | 게시 시각(ISO8601+시간대). 모르면 비움 → 경과 시간·창 비교 제외 |
| `observed_at` | 관측 시각(ISO8601+시간대, 필수). 창을 놓쳤어도 실제 시각 그대로 |
| `metric` | `views`, `replies_meaningful`, `replies_promotional`, `saves` … 누적 지표 |
| `value` | 화면에서 본 숫자. `—`이거나 못 읽었으면 **비움**(0 아님) |
| `surface` | 수치를 읽은 화면(`insights_detail`, `post_detail` …) |
| `source` | 근거 캡처·파일 경로. 캡처가 없으면 `manual:<관측자>` (지어낸 경로 금지) |
| `note` (선택) | 값을 비웠을 때 사유 코드: `login_wall`, `unreadable`, `dash_shown`, `missed_window` |

같은 시각에 다시 읽었으면 덮어쓰지 말고 새 `observed_at`으로 새 행을 만든다(같은 시각 다른 값은 충돌로 멈춘다).

템플릿: [assets/snapshot-template.csv](assets/snapshot-template.csv) — `EXAMPLE_` 행은 지우고 쓴다.

## 판정

핵심 규칙(세부는 [metric-rules.md](references/metric-rules.md)):

- 누적값은 **더하지 않는다**. 증가분 = 마지막 숫자 − 첫 숫자 관측(기준선).
- 비어 있는 값(null)은 0이 아니다. 첫 관측이 null이면 첫 숫자부터 기준선(`baseline_shifted`).
- `조회수`와 `조회한 사람`, 원글과 답글, 자기 글과 타인 글, 채널, 화면 수치는 섞지 않는다.
- 홍보성 답글(가입 링크·추천 코드)은 `replies_promotional`로 따로 센다.
- 항목 간 비교는 **같은 metric·유형·채널·게시 후 경과 창**(기본 1h·24h, 허용오차 max(0.25h, 창의 10%))에 실제 관측이 있는 항목끼리만, 보간 없이 한다.
- 같은 창·같은 화면 관측이 `--min-n`(기본 3) 미만이거나 화면이 섞이면 **판단 보류**.

결론 단계:

| 단계 | 조건 | 쓸 수 있는 말 |
| --- | --- | --- |
| 사실 | 스크립트가 계산한 값 | "A는 게시 후 24.7시간에 조회 23회, 기준선 대비 +23" |
| 신호 | 판단 보류지만 (a) 같은 창·같은 화면 관측이 n < min_n이거나, (b) 한 항목 안의 증가·정체 추세이거나, (c) 경과 시간·화면 차이가 **불리하게** 작용했는데도 같은 방향이 보임 | "A는 ○시간에 X회, B는 ○시간에 Y회라 ~일 수도 있어요. 같은 시점 비교가 아니라 결론은 아니에요." |
| 가설 후보 | 스크립트 판정 `가설 후보`(같은 창·같은 화면 n ≥ min_n) **그리고** 비교 조건 그룹마다 사람이 확인한 관측이 min_n 이상이며 한쪽이 일관되게 높음 | "~가 더 높다는 가설이 생겼어요." 몇 편으로 어떻게 검증할지는 `ab-testing`으로 넘긴다 |
| 판단 보류 | 위 조건 미달, 또는 경과 시간이 **유리하게** 작용한 쪽이 높을 뿐 | "아직 비교할 수 없어요" + 이유 |

- 스크립트의 `가설 후보`는 창에 들어온 **항목 수** 기준이다. 조건(예: 오전/오후) 열이 없으므로 그룹별 n은 사람이 확인한다.
- 순위, "더 많이 읽혔다", "더 잘됐다" 같은 단정형을 쓰지 않는다. 조회는 "보였다/조회 N회"로만 쓴다. 조회 수만으로 관심·구매 의사·고객 선호를 말하지 않는다.
- 고객 방향 판단은 CMO(고딘) 근거를 따로 받는다.

## 콘텐츠 피드백 루프

릴스·틱톡·유튜브 숏츠·캐러셀 발행 후 조회수와 핵심 행동(`saves`·`shares`·PostHog `deed_saved`·`signup`), 유지율·댓글 메모를 묶어 다음 편 수정점 1개를 고를 때 사용한다. 세부 기준은 [references/feedback-rules.md](references/feedback-rules.md)를 따른다.

1. 발행 시점에 [assets/hooks-template.json](assets/hooks-template.json) 형식으로 `item_id`, `channel`, `format`, `hook_text`, `hook_category`(한/영 자유), `cta_text`, `subtitle_style`을 기록한다.
2. 게시 후 **24h(±2.4h), 같은 화면**에서 `views`와 핵심 행동 지표를 CSV에 적고, 스튜디오의 유지율·댓글 메모(`viewed_vs_swiped`, `avg_watch_sec`, `retention_dip`, `rewatch_spike`, `comment_notes`)를 `hooks.json`에 덧붙인다.
3. 피드백 루프 스크립트를 실행한다(내부에서 `readout.py` 검증과 보류 게이트를 그대로 적용).
   ```bash
   python3 <skill-dir>/scripts/feedback_loop.py snapshots.csv \
     --hooks hooks.json \
     --conversion-metric saves \
     --window 24 \
     --min-n 3 \
     --format md
   ```
   - `--conversion-metric`: 핵심 행동 지표명(릴스 `saves`/`shares`, 앱 전환 `deed_saved`, 조회 단독이면 `""`).
   - 하드코딩 임계치 대신 현재 계정 24h 중앙값으로 `SCALE` / `FIX_CTA` / `FIX_HOOK` / `RESET`을 분류하며, `n < min_n`이면 `신호(판단 보류)`로 강등한다.
   - 다음 편에서는 **훅·CTA·자막 스타일·전환 시점 중 딱 1개만** 변경하고 나머지를 고정한다.

## 보고

```md
- 지표 질문: …
- 사실: (항목별 기준선→마지막, 증가분, 게시 후 시간, 화면). 의미 있는 답글 0건 같은 수준 값도 사실로 적는다
- 신호/가설 후보: … (단계 명시, 항목별 경과 시간 함께)
- 판단 보류 이유: … (같은 창 관측 수/최소 수, 화면 혼용, 조건 그룹별 편수 차이, 게시 시각 없음, 미관측 사유)
- 다음 행동 하나: 다음 글에서 바꿀 것 1개 (나머지는 고정)
- 다음 측정: 게시 후 24h(필수)·1h(가능하면)의 절대 시각, 같은 화면
```

사용자에게 쉬운 말로 쓴 예:

> 오후 두 글은 올린 지 19~20시간 만에 조회 58회·49회였고, 오전 글은 약 25시간에 23회였어요. 오후 글이 더 짧은 시간에 더 많이 보였지만, 세 글을 같은 시점에 잰 게 아니고 확인한 화면도 중간에 바뀌어서 아직은 "오후가 나을 수도 있다"는 신호까지예요. 다음 글은 올린 지 24시간에 같은 화면에서 재 볼게요.

## 운영

- 계정 화면 지표는 사용자 소유 증거다. 사용자가 보여 주거나 지니가 브라우저로 **읽기만** 해서 기록한다. 감시기·크론을 새로 만들지 않는다.
- 필수 관측은 **게시 후 24h(±2.4h), 같은 화면** 하나다. 게시 직후·1h는 가능할 때만. 한 번에 지표는 질문에 필요한 2–3개로 제한하고, 게시할 때 다음 측정 절대 시각을 보고에 미리 적는다.
- 원본 캡처는 해당 작업의 `work/`에만 두고 원격 보존·공개 채널 대상에서 제외한다. 공유가 필요하면 지표 영역만 잘라 타인 정보를 가린다. `source` 경로·파일명에도 타인 핸들을 넣지 않는다.
- 원본 근거 파일은 옮기거나 지우지 않는다.
- 산출물은 `outputs/managed/YYYY-MM-DD/<task-id>/`에 CSV·판독 결과·보고·`.managed-output.json`을 함께 둔다.

## 검증

```bash
python3 -m unittest discover -s <skill-dir>/scripts -p 'test_*.py' -v
```

새 규칙을 넣으면 테스트를 먼저 추가한다. 실데이터 적용 결과는 스킬이 아니라 해당 작업의 managed output과 결과 댓글에 남긴다.
