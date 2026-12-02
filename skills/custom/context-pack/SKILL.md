---
name: context-pack
description: 새 Infinity 접수나 여러 문서의 근거를 인계·재개할 작업에 필요한 Context Pack을 생성·재사용·갱신한다. 사용자가 컨텍스트 팩을 요청할 때도 사용하며, 단순 조회·대화·기본 문서 읽기에는 자동 적용하지 않는다.
---

# Context Pack

Context Pack은 이번 작업에 필요한 **문서 경로·읽을 구간·검색 범위·생성 시각을 묶은 작업별 안내서**다. 원문 전체나 읽기 완료 증명이 아니다. `status: ready`는 생성 성공만 뜻한다.

## 호출 조건

- **새 Infinity 접수:** 접수 스킬에서 호출한다. `route=infinity`, 준비된 checkout, Intent ID를 그대로 받으며 접수를 새로 시작하거나 중복 Intent를 만들지 않는다.
- **여러 문서의 근거를 묶어 인계·재개할 작업:** 작업 맥락을 보존할 필요가 있을 때 호출한다.
- **사용자의 명시적 요청:** `/skill context-pack <요청 내용>` 또는 자연어로 요청한 작업의 Pack을 준비한다. Pack 요청만으로 Intent 등록·작업 실행·외부 발송을 시작하지 않는다.
- 단순 조회·대화·세션 시작·기본 문서 읽기는 생성 조건이 아니다. 필요한 문서의 해당 절만 확인한다.

## 생성·재사용 판단

1. 현재 요청, 기존 작업 ID·Pack 경로, 실행 환경을 확인한다. 이미 아는 값은 다시 묻지 않는다. 저장소는 이 Prompt Archive checkout과 같은 workspace의 `knowledge-lab`, `infinity`를 사용하되 다른 실제 배치가 확인되면 그 경로를 사용한다.
2. 같은 작업의 기존 Pack이 있으면 요청·범위·route, 현재 route의 필수 경로·검색 범위, 선택된 문서 구간의 유효성을 대조한다. 여전히 맞으면 **같은 Pack을 재사용**한다. 단순 인계·에이전트 교체·턴 변경은 재생성 사유가 아니다.
3. 요청·범위·route 또는 필요한 근거·경로·구간이 달라졌거나 기존 Pack이 없으면 생성·갱신한다. 파일을 읽을 수 없다는 이유로 최신이라고 가정하지 않는다. 갱신 전 기존 근거를 보존하고 작업 기록에 갱신 이유를 남긴다. 과거 완료 Pack은 소급해서 고치지 않는다.
4. [context-routes.json](../../../../knowledge-lab/context-routes.json)의 해당 route만 확인한다. Infinity 접수는 `infinity`, 그 밖에는 주요 산출물에 맞는 `product`, `travel`, `content`, `operations`를 고르고 필요한 추가 근거만 작업 기록에 연결한다. 공통 필독 목록을 늘리지 않는다.

## 생성 커맨드

검색·파일 생성은 기존 Knowledge Lab 생성기 한 곳이 담당한다. 아래 자리표시자는 실제 checkout·요청·경로로 대체한다. 경로는 따옴표로 감싸고, 요청에 포함된 셸 문법을 실행하지 않도록 인자를 안전하게 전달한다.

```bash
python3 "<workspace-root>/knowledge-lab/scripts/build_context_pack.py" \
  --route <route> --request '<이번 작업 요청>' \
  --output '<저장 경로>'
```

- Infinity 접수: `<prepared-checkout>/intents/context/<intent-id>.json`에 저장한다. 준비된 checkout은 접수 스킬이 확정한 것을 그대로 사용한다.
- 일반 작업: `<knowledge-lab>/logs/context-packs/<작업-id>.json`에 저장한다. `--output`을 생략하면 파일 없이 JSON만 출력하므로 저장·인계 완료로 보고하지 않는다.
- 다른 workspace 배치에서는 `--workspace-root <실제-workspace-root>`로 route의 `/home/ubuntu/workspace` 기준 문서 경로를 변환한다. 이 옵션은 문서 경로 변환용이며 `zg` 검색은 실행한 Knowledge Lab checkout을 사용한다.
- **Infinity 등록 명령 실행기를 사용하는 작업**에서는 기존 `context.pack.build`를 사용한다. 입력은 `intent_id`, `route`, `request`, `output_path: intents/context/<intent-id>.json`이며 같은 생성기를 호출한다. 실행 형식·`--apply`·재시도 ID는 [명령 실행 문서](../../../../infinity/docs/command-execution.md#실행)를 따른다. 동일 결과 재시도는 같은 `command_id`, 실제 갱신은 새 결과 버전의 ID를 사용한다. 일반 KL Pack을 만들려고 Infinity ID·명령 계획을 새로 만들지 않는다.

생성 실패는 실패 원인과 영향을 밝힌다. `invalid`는 필수 경로 누락, `preflight_failed`는 검색 도구·인덱스 실패다. `no-wiki-match`는 검색 결과가 없다는 뜻이며 작업 차단 사유가 아니다. 실패한 갱신 뒤 남아 있는 예전 파일을 새 생성 성공으로 취급하지 않는다.

## 읽기와 인계

생성·재사용 뒤에는 [문서 검색 기준](../../../../knowledge-lab/source/openclaw-system/docs/DOCUMENT_SEARCH_PIPELINE.md#c-읽기와-검색)의 해당 절을 적용한다.

- `required_documents`의 작업에 필요한 절, `selected_context[].locator`의 선택 구간, `selected_operational_logs`의 일치 구간을 확인한다. 현재 컨텍스트에 온전한 최신 내용이 있으면 재사용한다. 링크를 따라 모든 문서를 연쇄적으로 읽지 않는다.
- 선택 구간의 근거가 부족하거나 예외·판단 기준을 다른 절에 맡기면 필요한 부분만 확장한다. 경로·검색 결과·receipt excerpt만으로 원문을 읽었다고 기록하지 않는다.
- 기존 Intent 또는 작업 기록에 Pack 경로, 실제 읽은 문서·구간, 검색어·사용 근거, 미확인점을 남긴다. Infinity의 `context_pack`, `context_documents_checked`, `context_searches` 및 실제 `wiki_pages` 기록은 호출한 접수·실행 절차에서 이어간다.
- 인계받는 에이전트도 같은 Pack을 사용하고 자신의 컨텍스트에 없는 필수 내용만 읽는다. 보고는 **생성/재사용/갱신 여부·경로·미확인점**으로 짧게 한다.
