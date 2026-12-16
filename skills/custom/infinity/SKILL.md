---
name: infinity
description: Linear 기반 Infinity 작업 운영. 자유 형식 요청을 Linear 이슈로 접수(/infinity <요청>)하거나, 상태 조회(/infinity status)·승인(/infinity 승인)·실행(/infinity run)을 하거나, 지니가 Linear Todo 인박스를 처리·대기·종료할 때 사용한다. 접수 필드, 상태 대응, L0–L3 권한, 리서치 모드, 산출물·결과 댓글·종료 기준을 소유한다.
---

# Infinity — Linear 기반 에이전트 작업 운영

사용자는 원하는 결과와 제약을 전달한다. 에이전트는 같은 Linear 이슈에 진행 상태와 완료 증거를 연결하고, 판단이 필요하면 대기 이유와 재개 조건을 남긴다.

2026-12-14부터 상태 원장은 `shdkej/infinity` 저장소의 `INTENTS.yaml`이 아니라 **Linear SAM 팀 이슈**다. 이 스킬이 Infinity 운영 정본이며, 과거 저장소는 이력 보관용이다.

**목차** · [도구](#도구) · [상태 대응](#상태-대응) · [명령](#명령) · [접수](#접수) · [실행](#실행) · [대기](#대기) · [종료](#종료) · [설계 원칙](#설계-원칙) · [참고 문서](#참고-문서)

## 도구

- Linear: `bash /home/sam/workspace/workspace-maestro/scripts/linear.sh <command>`. `~/.env`에서 `LINEAR_API_KEY`만 읽는다. 기본 명령은 [linear-native-node](../../external/linear-native-node/SKILL.md)를 따르며, 로컬 확장으로 `issue <ID>`가 댓글(`## Comments`)까지 출력하고 `--execute assign <ID> <me|none>` 및 `--execute create ... --assignee me`를 지원한다. 쓰기는 `--execute`가 필요하다.
- 키를 출력하거나 `~/.env`를 직접 열지 않는다. Linear 출력에는 워크스페이스 정보가 있으므로 외부로 옮기지 않는다.
- 정기 처리: Hermes 크론 `b8ae7219f679`(Genie Linear inbox)가 15분마다 **미배정 `Todo`**와 미기록 `Done` 변화를 감지해 지니를 깨운다. 담당자(`assignee`)가 지정된 `Todo`는 직접 세션 작업으로 보고 크론이 건드리지 않는다. 구성은 `workspace-maestro/scripts/README.md`.

## 상태 대응

| Infinity | Linear 상태 | 뜻 | 다음 행동 |
| --- | --- | --- | --- |
| Backlog | Backlog | 관찰로 모은 후보 | 사용자가 범위를 고른 뒤에만 Todo로 |
| Inbox | Todo (미배정) | 접수되어 크론 실행 대기 | 지니 크론이 하나씩 착수 (담당자 지정 Todo는 직접 세션에서 처리) |
| Active | In Progress | 실행 중 (최대 3건) | 증거와 다음 행동 갱신 |
| Waiting | In Review + `대기:` 댓글 | 진행 조건 미충족 | 댓글의 대기 담당·재개 조건 확인 |
| Archive | Done | 검증까지 끝난 결과 | 결과 댓글 확인, 후속 이슈 연결 |
| 취소·중복 | Canceled / Duplicate | 진행하지 않음 | 사유 댓글 |

- Intent ID는 Linear 식별자(`SAM-123`)다. 새 ID 체계를 만들지 않는다.
- In Progress 표시는 살아 있는 실행의 증거가 아니다. 최근 댓글·산출물·세션으로 확인한다.

## 명령

| 요청 | 행동 |
| --- | --- |
| `/infinity <요청>` | [접수](#접수) 절차로 중복을 확인하고 Todo 이슈를 만든다. 식별자를 돌려준다. |
| `/infinity status` | `issues --team SAM --state <상태>`로 Todo·In Progress·In Review를 요약한다. In Review는 `대기:` 댓글의 담당·필요 입력을 함께 보여 준다. |
| `/infinity 승인`, `/infinity approve` | 대상 이슈와 승인 항목을 특정하고 [권한 기준](references/permissions.md)으로 승인 주체·범위를 확인한다. 승인 내용을 댓글로 남기고 Todo 또는 In Progress로 되돌린다. |
| `/infinity run` | Todo에서 우선순위가 가장 높은 이슈 하나를 [실행](#실행)한다. 정기 실행은 Hermes 크론이 맡는다. |

## 접수

1. **중복 확인:** `issues --team SAM --limit 100`과 Done/Canceled 최근 이슈에서 같은 목적을 찾는다. 열린 이슈가 있으면 그 식별자를 쓴다. Done에 있으면 결과를 안내하고, 새 작업이 정말 필요할 때만 원 이슈를 링크한 후속 이슈를 만든다.
2. **본문 필드:** 이슈 설명에 아래 네 필드를 **각각 따로** 쓴다. 요청 원문은 별도 인용으로 보존한다. 과거 이슈에 값이 없으면 추정해 채우지 않고 `미기록`으로 둔다.
   - `원래 목적`, `받을 결과`, `제외 범위`, `성공 증거`
   - 산출물 작업은 `지표 질문`, `지표 신호`, `지표 판단 기준`도 적는다.
   - 사용자가 직접 말한 절대 마감만 `마감`(시간대 포함)으로 적는다. 추정하지 않는다.
   - 리서치는 `리서치 모드`(`탐색형` / `의사결정형`, 아래 [리서치](#리서치))를 적는다.
3. **제목:** 대상·행동·산출물이 보이는 한국어 한 줄.
4. **생성:** `--execute create SAM "<제목>" "<본문>" --priority <등급>`. 크론 자동 처리할 정형 작업은 **미배정**으로 두고, 사용자의 직접 판단·깊은 세션이 필요한 작업은 `--assignee me`로 담당자를 지정한다(이후 변경은 `--execute assign <ID> me|none`). 생성 응답의 식별자를 확인한 뒤에만 접수됐다고 말한다.
5. 비단순 작업은 [context-pack](../context-pack/SKILL.md)을 적용하고 Pack 경로를 첫 댓글에 남긴다.

라우팅 기준:
- 비단순 조사·비교·생성·초안·후보·기획 등 산출물이 생기는 일은 기본으로 이슈로 접수한다. 사용자가 명시했거나 1분 안팎의 아주 작은 일만 바로 처리한다.
- Instagram 관련(이미지·카드·릴스·캡션·훅·아이디어·재가공)은 항상 이슈로 접수하고 지니가 실행한다.
- 고객·사용자에게 실질 영향이 있는 결과(고객 대상 콘텐츠·제품 가치·온보딩·포지셔닝·시장 판단·브랜드·디자인 방향)는 완료 전에 CMO(고딘) 의견을 받는다. 받지 못했으면 `CMO 검토 대기`로 기록하고 받은 것처럼 쓰지 않는다. 임시 Marketer 역할이 CMO 결정권을 대신하지 않는다.

## 실행

1. 우선순위(Urgent→High→Medium→Low→No priority), 같으면 오래된 순으로 **한 번에 하나**를 고른다. In Progress가 이미 3건이면 새로 착수하지 않는다. 같은 프로젝트의 쓰기는 하나씩 한다.
2. 착수 즉시 `--execute status <ID> "In Progress"`와 착수 댓글(목표·계획·완료 조건)을 남긴다.
3. [권한 기준](references/permissions.md)을 적용한다. L0·L1은 실행, L2는 자체 승인 조건을 모두 만족할 때만 진행하고 `승인: 에이전트 자체 승인 L2`·근거·영향·검증을 댓글에 남긴다. 사용자 명시 승인이 필요한 L2와 L3는 실행하지 않고 [대기](#대기)로 넘긴다.
4. 판단·산출물·변경이 생기는 작업은 `/home/sam/AGENTS.md`의 실행 방식대로 Planner·Developer·Marketer·Operator 임시 역할이 독립 판단 후 한 번 교차 검토하고, 지니가 통합한다. 복잡도(`단순|보통|복잡`)는 역할 참여 여부가 아니라 분량·깊이만 정한다. 역할 세션이 실행되지 못하면 역할당 1회 재시도 후 대기로 둔다.
5. 실행 위치는 `클라우드가 준비하고 로컬이 실행한다`. 파일·브라우저·테스트처럼 실제 환경이 필요한 일은 결과를 직접 검증할 수 있는 곳에서 한다. 비단순 코드 작업은 대상 저장소의 workflow-master, 없으면 [공용 workflow-master](../workflow-master/SKILL.md)를 따른다.
6. 사용자 소유 외부 증거(게시물·반응 수·스크린샷·계정 전용 화면)는 추정하지 않는다.
7. 진행 중 단계가 바뀌면 짧은 댓글로 현재 상태와 다음 단계를 남긴다. 막히면 원인·영향·다음 조치를 즉시 남긴다.
8. 실행마다 실제로 읽은 문서·검색·근거를 댓글이나 산출물에 남긴다. 검색 후보는 읽은 증거가 아니다.

### 리서치

- 기본은 `탐색형`: 사례·시장 지형·트렌드·"무엇이 있나" 질문. 탐색 지도·주요 갈래·사례·불확실성·열린 질문을 쓰고, 결론·추천으로 성급히 수렴하지 않는다.
- `의사결정형`은 사용자가 결과가 큰 선택(투자·도입·구매·출시·가격·법률·명시적 검증)을 요청할 때만. 결론 먼저, 결론을 바꾸는 조건, 근거·비교, 버린 대안, 다음 결정 하나.
- 모드가 모호하면 구매·배포·공개 행동처럼 되돌리기 어려운 결정이 걸릴 때만 한 번 묻는다. 아니면 탐색형으로 하고 추천이 아님을 밝힌다.
- 세부 계약(최종본 흐름, 근거·반증, 광범위 사례·SNS 수집, 보존 게이트)은 [리서치 계약](references/research.md).

### 큰 작업·마감

- 하나의 이슈를 단계 묶음(기획→개발→검증)으로 만들지 않는다. 사용자가 체감하는 기능 하나마다 `계획 → 구현/조사 → Red 검증 → 마감 확인`을 끝내고 다음으로 간다. 각 leaf는 최대 30분.
- 명시된 `마감`이 있을 때만 leaf를 자동 확장한다. 없으면 계획된 leaf만 마치고 종료한다.
- 계획 양식·실행 측정·Red 프로토콜은 [큰 작업 계약](references/large-tasks.md).

### 시각 산출물

참조 이미지가 있거나 카드·캐러셀·썸네일·릴스 등 사용자용 시각물은 [시각 납품 계약](references/visual.md)을 따른다. Red는 실제 렌더 파일을 직접 연다.

## 대기

In Review로 옮기고 댓글 첫 줄을 `대기: <담당> — <필요한 것>`으로 쓴다.

| 담당 | 남길 것 | 처리 |
| --- | --- | --- |
| `user` | 필요한 결정·승인·입력 하나, 해당 L등급 | 현재 승인 범위로 해결할 수 없는 것만 요청 |
| `external` | 외부 조건과 확인 방법 | 조건이 바뀌면 재개 |
| `agent` | 실패 근거·시도한 대안·다음 재시도 시각 | 지니가 자율 재시도 (In Progress 유지 가능) |

- 대기 전에 되돌릴 수 있고 비용 없는 읽기·준비 단계를 먼저 시도한다. 인증·OTP·결제·법적 동의·권한 변경·공개 행동·계정 생성·파괴적 작업 같은 경계에서만 멈춘다.
- 도구·렌더러·브라우저 장애 하나는 사용자 대기 사유가 아니다. 현재 경로 복구 → 격리 프로필/소프트웨어 렌더 → 다른 브라우저·노드 → 재현 가능한 대체 검증 순으로 시도하고 근거를 남긴다.
- 결과 기록·검증·원격 확인 같은 마감 작업이 남은 것은 대기가 아니다. 지니가 바로 끝낸다.
- 같은 이유가 반복되면 대안·사용자 결정·규칙 수정 중 하나로 연결하고 같은 댓글을 쌓지 않는다.
- 사용자가 승인하면 승인 범위를 댓글로 남기고 Todo(다음 크론이 처리) 또는 In Progress로 되돌린다.

## 종료

1. **결과 확정:** 요청·`성공 증거`와 대조한다. 산출물은 `/home/sam/workspace/outputs/managed/YYYY-MM-DD/<이슈ID>/`에 요약·근거·관측 시각·변화·다음 행동·`.managed-output.json`과 함께 둔다. 중간물은 `work/`, 사용자에게 줄 답은 `final/`.
2. **Red 검증:** 산출물이 있는 리서치와 리서치 외 납품물은 독립 Red 검토 `PASS`가 필요하다. 미해결 P0·timeout·미응답은 PASS가 아니다.
3. **리포트:** 리서치는 전체 Markdown 원문(`final/<slug>-report.md`)과 HTML 요약을 함께 둔다. HTML은 [리포트 템플릿](assets/report-template.html)을 쓰고 `python3 <skill-dir>/scripts/validate_research_report.py <report.html>`을 통과해야 한다. 형식은 [산출물 계약](references/deliverables.md).
4. **결과 댓글(Archive Card):** 아래 형식으로 남긴다.

   ```md
   ## 결과
   [프로젝트] …
   [상태] …
   [결과 기준] …
   [다음 행동] … (후속 이슈: SAM-…)

   - 결과 요약: 한 줄
   - 산출물: final 경로 / 리포트 경로
   - 커밋: repo@sha (원격 확인 결과)
   - URL: 라이브 위치
   - 검증: Red PASS 근거, 테스트·렌더·라이브 확인
   - 지표 결과 / 다음 판단 (근거 없으면 보류 + 이유)
   - 사용한 스킬: 이름·용도 (없으면 없음)
   - 남은 위험
   ```

5. **상태:** 검증까지 끝났으면 Done. 성공하지 못한 작업을 Done으로 닫지 않는다. 마감을 놓쳤으면 `마감 미달` 결과 댓글(완료/미완료 leaf, 실제 차단 원인, 시도한 대안, 자율 재시도 가능 여부, 개선점)을 남기고 In Review.
6. **연속성:** 원래 목표가 남아 있으면(설계·조사만 끝났는데 구현·배포가 목표, 결과에 "미구현"·"별도 작업"이 있음) 후속 이슈를 Todo(안전·명확) 또는 Backlog(슬롯 정리 필요)로 만들고 링크한다. 승인이 필요한 다음 행동은 이슈만 만들고 실행하지 않는다. 범위가 늘어난 일은 기존 이슈를 되살리지 않고 새 이슈로.
7. **지식:** 장기 판단에 재사용할 결과는 Knowledge Lab 승격 여부를 결과 댓글에 `지식 승격: 승격|유지|교체`와 이유로 남긴다. 승격하면 해당 저장소 커밋까지 확인한다.
   - `승격` 위치: KL `source/infinity/{리서치,마케팅,제품}/YYYY-MM-DD-한국어-제목.md`. `final/`의 최종본을 복사하고 머리에 frontmatter(`title`, `date`, `category`, `linear_id: SAM-…`, `source: outputs/managed/YYYY-MM-DD/<이슈ID>/final/<파일>`)를 붙인다. `source/infinity/README.md` 목록에 한 줄 추가한다.
   - `교체`면 같은 주제의 이전 문서를 새 문서로 교체하고 README 행을 바꾼다. 중간물(`work/`)은 올리지 않는다.
8. **게시:** 저장소 변경은 의도한 경로만 커밋·push하고 원격 SHA를 확인한다. 화면·배포가 걸린 일은 라이브에서 확인한 뒤에만 완료라고 쓴다.

알림은 Linear가 담당한다. 에이전트는 진행 알림을 따로 보내지 않는다. 사용자에게 직접 말할 것은 승인 요청·즉시 결정이 필요한 차단·의미 있는 실패뿐이다.

## 설계 원칙

| 원칙 | 설명 |
| --- | --- |
| Heartbeat Loop | 스케줄에 깨어나 일감 확인→실행→보고→수면 ([Paperclip](https://github.com/paperclipai/paperclip)) |
| Plan-Based Autonomy | 검증된 계획 안에서 자율 작업 ([Superpowers](https://github.com/obra/superpowers)) |
| Context Chaining | 각 단계 산출물이 다음 단계 입력 (gstack) |
| Verifiable Criteria | 모호한 목표 대신 측정 가능한 성공 기준 ([Karpathy](https://github.com/forrestchang/andrej-karpathy-skills)) |
| Permission Boundary | 자율성은 L0–L3 경계 안에서만 |
| Reuse Before Create | 새로 만들기 전에 기존 이슈·문서·도구를 먼저 확인 |
| Cloud-Prep-First | 클라우드는 조사·초안·순서화, 로컬은 실제 환경·권한이 필요한 실행 |

운영 품질 점검은 같은 기준으로 한다: 접수 체류 이유, 동시성·대기 담당, 결과의 실제 열람 가능성, 상태 정합성, 근거 없는 반복 차단, no-op 댓글·중복 문서·불필요한 알림. 한 번의 사건을 장기 규칙으로 만들지 않고, 반복되어 다음 행동을 바꿀 때만 이 스킬을 고친다.

## 참고 문서

현재 작업에 해당하는 것만 읽는다.

| 필요한 일 | 문서 |
| --- | --- |
| 승인 범위 판단 | [references/permissions.md](references/permissions.md) |
| 리서치 설계·최종본 | [references/research.md](references/research.md) |
| 산출물 경로·HTML 리포트·결과 형식 | [references/deliverables.md](references/deliverables.md) |
| 큰 작업 계획·마감·실행 측정·Red | [references/large-tasks.md](references/large-tasks.md) |
| 시각 산출물 | [references/visual.md](references/visual.md) |
| 2026-12-14 이전 작업 이력 | `shdkej/infinity` 저장소 (`INTENTS.yaml`, `intents/archive/`, `artifacts/`, `reports/`) |
