# 산출물 계약

원본: `shdkej/infinity`의 `ARTIFACT_RULES.md`. 저장소 원장·대시보드 전용 규칙은 Linear 결과 댓글로 바꿨다.

## 경로

| 경로 | 역할 |
| --- | --- |
| Linear 이슈 본문 | 요청 원문·네 가지 의도 필드·metric·deadline |
| Linear 댓글 | 착수·진행·대기·결과(Archive Card)·승인 기록 |
| `/home/sam/workspace/outputs/managed/YYYY-MM-DD/<이슈ID>/work/` | 계획·근거·초안·역할 검토. 최종 후보는 `work/candidate/`, Red 판정은 `work/red/` |
| `…/<이슈ID>/final/` | 사용자 질문에 답하는 최종 원문·구현물·데이터 |
| `…/<이슈ID>/report-<timestamp>.html` | 실행 결과 요약 HTML |
| `…/<이슈ID>/.managed-output.json` | 관리 산출물 메타 (Knowledge Lab `AGENT_WORKSPACE_OUTPUTS.md` 기준) |
| 대상 소스 저장소 | 구현·테스트·배포 |

## 원칙

1. **결과는 이슈에서 한 번에 찾을 수 있어야 한다.** 결과 댓글 하나로 최종 산출물·리포트·커밋·URL·다음 행동까지 닿아야 한다.
2. **중간물과 최종물을 섞지 않는다.** 소스 노트·비교 작업지·역할별 초안·Red 검토·계획은 `work/`. 사용자가 열 답은 `final/`에만. `work/` 문서가 결과 댓글의 대표 링크가 되지 않는다.
3. **진행 중 이슈는 짧게.** 분석을 이슈 본문에 쌓지 않고 산출물 파일을 만든 뒤 댓글로 링크한다. 읽을 만한 중간 산출물이 생기면 경로를 댓글에 남긴다.
4. **같은 결과를 `detail`, `draft`, `summary copy` 이름으로 다시 만들지 않는다.** 같은 실행의 Markdown·HTML 리포트를 중복 생성하지 않는다.
5. **Done은 프로젝트 종료와 다를 수 있다.** 원래 목표가 남아 있으면 후속 이슈를 만들어 링크한다.

## 분류

결과 댓글에 세 축을 적는다. 새 프로젝트 태그는 반복될 때만 추가한다.

| 필드 | 개수 | 값 |
| --- | --- | --- |
| `projects` | 1~3 | `virtue`, `infinity`, `knowledge-lab`, `agent-wiki`, `openclaw`, `infrastructure`, `personal-ops`, `research-bank`, `naver-shopping` 등 |
| `task_type` | 1 | `research`, `strategy`, `design`, `implementation`, `verification`, `maintenance`, `monitoring`, `coordination` |
| `topics` | 0~3 | `growth`, `marketing`, `product`, `activation`, `retention`, `analytics`, `ai-agents`, `llm`, `wiki`, `automation`, `workflow`, `dashboard`, `infra`, `security`, `calendar`, `review`, `finance`, `health`, `content` |

## 완료 전달 체크리스트

| 항목 | 범위 | 기록 |
| --- | --- | --- |
| HTML 요약 | 모든 리서치, 구현·디자인·운영 산출물 | 결과 댓글의 리포트 경로 |
| 전체 Markdown | 모든 리서치 | `final/<slug>-report.md` |
| 리포트 길이 | 사용자용 최종본 | 문자 수와 `too_short|fit|too_long` 판정 (분량 목표가 아니라 관측값) |
| 리포트 흐름 | 리서치·HTML 산출물 | 탐색형은 범위/지도 → 발견 → 불확실성·열린 질문, 의사결정형은 결론 → 근거/비교 → 한계 → 다음 행동 |
| 사용한 스킬 | 실제로 읽고 쓴 스킬 | 이름·용도·근거 경로. 없으면 `없음`과 이유. 단순 도구 호출은 스킬 사용이 아니다 |

## HTML 리포트

[`assets/report-template.html`](../assets/report-template.html)의 `rich-v1` 구조를 복사해 `{{...}}`를 채운다.

- **결론 2축 필수:** 축1 = 맥락/대상/문제(왜 했나), 축2 = 결과/해법/발견(그래서 어떻게 됐나). 작업하면서 두 답을 먼저 정하고 쓴다.
- 축 라벨과 색은 `task_type`으로 고른다.

| 성격 | task_type | 축1 | 축2 | `--a1` / `--a1-deep` |
| --- | --- | --- | --- | --- |
| 조사형 | research | 무엇을 조사/정리했나 | 핵심 결과 | `#5a6f8a` / `#3f536e` |
| 개선형 | strategy, design, implementation | 무엇이 문제였나 | 어떻게 해결하나 | `#a9745a` / `#8a5c45` |
| 감시형 | verification, maintenance, monitoring | 무엇을 점검했나 | 이상 여부·조치 | `#b08545` / `#8a6633` |
| 범용 | coordination, 기타 | 무엇을 했나 | 결과 | 조사형 색 |

- 순서: `id·상태 → 제목·dek → 두 축 → 핵심 내용 → 상세(접기) → 메타`. JS·외부 리소스 없이 인라인 `<style>`과 `<details>`만 쓴다. 배경 `#f4f2ea`, 축2 sage는 고정.
- 모바일 390px에서 긴 URL·코드·경로가 줄바꿈되고 표가 가로로 넘치지 않아야 한다(`document.documentElement.scrollWidth <= window.innerWidth`). 브라우저 확인을 못 했으면 CSS 점검과 실제 렌더 미검증을 구분해 적는다.
- 발견·근거·제약·다음 질문이 겹치지 않게 먼저 나누고 쓴다. 내부 로그나 링크 목록으로 본문을 대신하지 않는다.
- 마케팅 리포트는 계승한 기준·새로 배운 점·다음 실행에서 바꿀 규칙을 남긴다. 반복 가능한 판단만 마케팅 정본에 올린다.
- 위임 결과에 리포트가 빠졌으면 관측한 결과로 보강한 뒤 닫는다. 채팅 요약으로 대체하지 않는다.

## 결과 댓글 (Archive Card)

SKILL.md의 [종료](../SKILL.md#종료) 형식을 쓴다. `[프로젝트] / [상태] / [결과 기준] / [다음 행동]` 블록은 사람이 이슈만 보고도 무엇이 끝났고 어떻게 이어지는지 알게 하는 요약이다.

`[다음 행동]`이 `없음`·`완료`가 아니면 같은 목적의 열린 이슈가 있는지 확인한 뒤 후속 이슈를 만든다. 공개 게시·광고·DM/댓글·계정 연결·비용·권한·자격증명·파괴적 변경이 포함된 다음 행동은 이슈만 만들고 사용자 승인 전에는 실행하지 않는다.

## 실행 방식 기록

결과 댓글에 `execution_mode`와 `complexity_tier`를 남긴다.

- `multi_subagent_roles`: 기본값. Planner·Developer·Marketer·Operator 임시 세션 각각의 세션 ID·1차 판단·교차 검토 결론을 남긴다. 하나라도 증거가 없으면 Done이 아니다.
- `multi_subagent_roles_blocked`: 한 역할이라도 실행되지 못함. Done 대신 대기로 두고 재개 조건을 적는다.
- `single_genie_roles_fallback_user_approved`: 역할 세션을 실행할 수 없고 사용자가 이번 작업의 직접 실행을 명시 승인한 경우만.
- `complexity_tier`: simple은 역할별 1–3개 항목과 짧은 상호 검토, medium은 근거·위험·다음 행동이 있는 역할 섹션과 한 차례 반박·응답, complex는 역할별 독립 산출물과 필요한 조정 라운드. 지니는 다수결이 아니라 근거로 통합한다.

## 연속성 게이트

다음 중 하나라도 참이면 Done 전에 후속 상태를 정한다.

- 원래 요청이 배포·사용 가능한 기능인데 이번 이슈는 설계·조사·목록화만 끝냈다.
- 다음 행동이 실제 구현·배포·검증을 요구한다.
- 사용자가 "계속", "프로젝트", "앱", "대시보드", "사이트"처럼 장기 산출물을 기대했다.
- 결과에 "미구현", "승인 필요", "별도 작업" 같은 문구가 있다.

후속 상태: Todo(다음 단계가 명확·안전), Backlog(우선순위 정리 필요), In Review(사용자 결정·계정·비용·권한·비밀값·공개 발송·파괴적 작업 필요), 없음(원래 목표가 실제로 끝났거나 사용자가 중단).
