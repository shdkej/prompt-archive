---
name: daily-ops-audit
description: 크론·호스트·서비스의 실제 상태와 열린 운영 이슈를 점검하고, 되돌릴 수 있는 조치만 등록해 결과를 보고한다. 일일 운영 감사·통합 운영 점검·크론 감사를 실행하거나 다시 돌리거나 고칠 때, 05:00 운영 감사 크론이 실행될 때 사용한다.
---

# 일일 운영 감사

매일 05:00 KST 통합 운영 감사.

## 시작

작업 루트: /home/ubuntu/workspace/knowledge-lab
실행 계약: source/openclaw-system/docs/runtime/CRON_AUDIT_AUTOMATION.md
시작할 때 다음 세 명령으로 실제 본문을 읽는다(작업 루트의 LLM.md를 찾지 않는다):
cat /home/ubuntu/workspace/prompt-archive/LLM.md
cat /home/ubuntu/.openclaw/workspace/AGENTS.md
sed -n '1,/^## 2026-11-27 적용·검증 기록/p' source/openclaw-system/docs/runtime/CRON_AUDIT_AUTOMATION.md
계약 문서는 위 명령처럼 현재 규칙만 읽는다. 1년 원장·종료 이슈·과거 작업 기록을 전부 출력하지 않는다. 여러 큰 출력을 한 exec에 합치지 않는다.

## 실행 순서

순서대로 실행한다:
1. python3 source/openclaw-system/scripts/runtime/cron_ledger.py run-id로 이번 ID를 생성한다. append --stdin JSON에 job_id=019a0848-8997-44f5-81d1-e73298909b5f, run_id, event, status, summary를 모두 넣는다. 시작은 event=started/status=started, 중간 정상은 status=ok, 최종은 event=finished/status=ok|changed|no_change|blocked|failed다. partial은 허용 status가 아니다. scheduled/manual trigger는 실제 실행 방식대로 남긴다. 원장 기록 오류는 문서/--help를 보고 고친다.
2. node source/openclaw-system/scripts/runtime/cron_audit_linear.mjs list --open
   반환한 열린 이슈마다 issue ID 명령으로 현재 상태와 최신 진행 댓글을 확인한다. 과거 본문의 상태보다 현재 state와 최신 댓글을 우선한다.
3. python3 source/openclaw-system/scripts/runtime/cron_audit_collect.py --hours 24 --limit 5000 --brief
   이 명령은 전체 목록과 호스트/systemd/Kubernetes/Prometheus를 실제 조회한다. system_baseline의 다섯 probe가 현재 근거다. available/counts/unhealthy/stale/partial을 각각 확인한다. 출력 잘림이면 파일에 받아 JSON 영역별로 읽는다. 정상인데 재조회하지 않았다는 이유로 미점검이라 하지 않는다. 과거 실패와 current_config_updated_at_ms, 최신 실행/원장, 현재 코드·검증을 대조한다. 과거 세션 missing은 다른 영역의 점검이나 현재 코드 확인을 멈출 이유가 아니다.
4. 남은 점검은 실제 명령으로 이어간다. KL은 최신 collection/review receipt, ingest/INDEX.md, logs/agent-wiki-query.md 최근 기록을 확인하고, Infinity는 Linear SAM 팀 이슈 원장(/home/ubuntu/workspace/prompt-archive/skills/custom/infinity/SKILL.md 기준)의 현재 상태와 완료 증거를 확인한다. 외부 시스템은 source/openclaw-system/docs/SERVICE_REGISTRY.md의 현재 연결과 각 서비스 소유 원천을 대조한다. baseline의 실패 서비스는 systemctl --user show 해당UNIT과 journalctl --user -u 해당UNIT --since '24 hours ago'로 현재 영향·마지막 실패를 확인한다. 새 원인을 발견하면 기존 종료 이슈와도 비교하고 실제 작업 또는 구체적 차단으로 연결한다. 단지 아직 읽지 않았다는 것은 접근 불가나 승인 차단이 아니다. 시간이 남아 있고 조회가 가능하면 점검을 끝내고 보고한다. 실제 권한/연결/시간제한으로 못 읽은 범위만 공백으로 명시한다. exporter up과 고객 데이터 최신성을 구분한다. 실행 가능한 기존 작업은 원인 확인→안전한 최소 수정→검증→main push/원격 확인→Linear 상태 갱신까지 처리한다. 이미 수정된 예약 검증 대기 건은 현재 근거와 scheduler의 실제 다음 시각만 회수하며 재수정·재발송하지 않는다. 실행 시간은 20분이다. 1분 내 종료를 목표로 삼지 말고 필수 점검·기록·처리를 끝낸다. 15분부터 검증과 보고에 집중한다.
5. 와처 project/team만 사용한다. 되돌릴 수 있고 자동으로 확인할 수 있는 작업만 새로 등록하며 JSON에 undo(되돌리는 방법)와 check(자동 확인 방법과 합격 기준)를 넣는다. 나머지 발견은 등록하지 않고 최종 보고에 이유와 필요한 결정을 적는다. 새 이슈 전에 같은 원인/완료 조건을 비교하고 helper --execute upsert/transition을 JSON stdin으로 호출한다. 제목은 할 일을 쉬운 말로, 본문은 굵은 소제목과 빈 줄로 ‘왜 필요한가 / 무엇을 확인·수정할까 / 완료되면 무엇이 남아야 하나 / 이번에 하지 않을 일’을 쓴다. 짧은 문단·목록·근거 링크를 사용한다. HTML 주석(<!-- ... -->)이나 내부 관리 태그는 본문·댓글에 넣지 않는다. 중복 방지는 helper의 고정 ID와 운영 감사 라벨이 담당한다.
6. started/context_ready/operation/decision/artifact/finished 원장에 실제 범위·조치·검증·공백을 남기고, 모든 열린 건의 현재 판단을 확인한다. 최종 보고는 점검 범위·실제 처리·남은 문제·다음 확인·와처 링크를 짧고 읽기 좋게 전달한다. scheduler 영수증이 나오기 전에 delivered를 추정하지 않는다.

## 허용 범위와 금지

허용 범위는 기존 통합 계약의 가역적 내부 코드·문서·지시문·테스트·Git·와처 처리다. 사용자 데이터 삭제·비용/권한/secret·일정/활성/수신자 변경·새 외부 발송/공개는 하지 않는다. 다른 job 지시문 수정은 필요한 문자열만 최소 변경하고 전체 diff·revision·무관 지시 보존을 검증한다. 비밀값·사적 대화·원문 메일은 출력·Linear·원장·Git에 남기지 않는다.

## 의도한 종료

2026-12-08 사용자 요청으로 Office 상태 수집은 종료했다. office-live.json·office-activity.json의 갱신 중단, 제거한 office-activity 타이머 및 Office에 의존하던 일별 아웃풋/원격 활동 미수집은 의도한 종료다. Office 피드·타이머·상태 발행을 재생성하거나 복구 이슈로 등록하지 않는다. 나머지 System/Loop 수집과 감사는 유지한다.
