---
name: context-pack
description: Use when 새 Infinity 접수, 여러 문서의 근거를 인계·재개할 작업, 또는 사용자의 명시적인 컨텍스트 팩 요청을 다룰 때. 단순 조회·대화·세션 시작에는 적용하지 않는다.
---

# Context Pack

Context Pack은 **작업 요청·문서 경로·읽을 구간·검색 기록을 묶은 안내서**다. `status: ready`는 생성 성공이며 원문 읽기 완료 증명이 아니다. 읽기·검색 규칙은 [문서 검색 기준](../../../../knowledge-lab/source/openclaw-system/docs/DOCUMENT_SEARCH_PIPELINE.md#c-읽기와-검색)이 소유한다.

## 호출 조건

- 새 Infinity 접수는 접수 스킬의 준비된 checkout·Intent ID와 `route=infinity`를 받는다. 중복 접수하지 않는다.
- 여러 문서의 근거를 인계·재개할 때, 또는 `/skill context-pack <요청>`·자연어로 Pack을 요청할 때 사용한다. Pack 요청만으로 작업 실행·외부 발송을 시작하지 않는다.
- 단순 조회·대화·세션 시작·기본 문서 읽기는 생성 조건이 아니다.

## 생성·재사용 판단

1. 현재 요청·작업 ID·기존 Pack·실제 checkout을 확인한다. 기본 저장소는 이 Prompt Archive와 같은 workspace의 `knowledge-lab`, `infinity`다. [context-routes.json](../../../../knowledge-lab/context-routes.json)에서 `infinity`, `product`, `travel`, `content`, `operations` 중 해당 route만 확인한다.
2. 기존 Pack의 요청·범위·route, 필수/조건부 경로·검색 범위와 선택 구간이 현재 작업에도 맞으면 **재사용**한다. 달라졌거나 파일이 없으면 기존 근거를 보존하고 갱신 이유를 작업 기록에 남긴 뒤 생성·갱신한다. 단순 인계·턴 변경으로 재생성하거나 과거 완료 Pack을 소급 수정하지 않는다.
3. `--request`에는 원래 요청과 제약을 보존하고, `--query`에는 **작업 대상을 첫 단어로**, 이어서 문제의 핵심어를 넣는다. 예: `여행 일정 이전 경험`. 검색 방법·관련성 판단은 문서 검색 기준을 따른다.

## 생성 커맨드

검색·파일 생성은 기존 Knowledge Lab 생성기 한 곳이 담당한다. 자리표시자를 실제 값으로 바꾸고 요청 속 셸 문법이 실행되지 않도록 인자를 안전하게 전달한다.

```bash
python3 "<workspace-root>/knowledge-lab/scripts/build_context_pack.py" \
  --route <route> --request '<이번 작업 요청>' \
  --query '<대상·문제 핵심어>' \
  --output '<저장 경로>'
```

- 저장: Infinity는 접수 스킬의 `<prepared-checkout>/intents/context/<intent-id>.json`, 일반 작업은 `<knowledge-lab>/logs/context-packs/<작업-id>.json`. `--output` 생략은 JSON 출력만 하며 저장 완료가 아니다.
- 다른 workspace에서는 `--workspace-root <실제-workspace-root>`로 route의 Ubuntu 기준 경로를 변환한다. 필수·조건부 문서는 변환된 절대경로 한 벌로 기록하며, 검색은 생성기를 실행한 Knowledge Lab checkout에서 한다.
- Infinity 명령 실행기를 쓰는 작업은 `context.pack.build`의 `intent_id`, `route`, `request`, `query`, `output_path`로 같은 생성기를 호출한다. 동일 결과 재시도는 같은 `command_id`, 실제 갱신은 새 결과 버전 ID를 쓴다([실행 형식](../../../../infinity/docs/command-execution.md#실행)). 일반 Pack을 위해 Infinity ID·계획을 새로 만들지 않는다.

실패는 원인·영향을 밝힌다. `invalid`는 필수 경로 누락, `preflight_failed`는 검색 도구·인덱스 실패다. `no-wiki-match`는 관련 구간이 없다는 뜻이며 작업을 차단하지 않는다. 갱신 실패 뒤 남은 예전 파일을 새 결과로 보고하지 않는다.

## 읽기와 인계

Pack의 `reading_guide`가 가리키는 문서 검색 기준 C·D를 적용한다. 이 필드가 없는 과거 Pack은 위 정본 링크의 C·D를 적용한다. 기존 Intent/작업 기록에 Pack 경로를 연결하고 같은 Pack을 인계한다. 보고는 **생성/재사용/갱신 여부·경로·미확인점**으로 짧게 한다.
