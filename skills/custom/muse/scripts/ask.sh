#!/usr/bin/env bash
# 뮤즈 웹(muse.ai)에 질문 하나를 보내고 답과 링크를 출력한다.
#   ask.sh "질문"        보내고 최대 WAIT초(기본 50) 기다린다
#   ask.sh --read "질문"  다시 보내지 않고, 이미 보낸 질문의 답만 읽는다
#   ask.sh --close        브라우저 작업 공간을 닫는다
# 종료 코드: 0 답 완료, 2 사용법 오류, 3 로그인 필요, 4 답이 아직 진행 중(--read로 이어 읽기), 5 전송 미확인
set -euo pipefail
EGO="${EGO_BROWSER:-$HOME/.local/bin/ego-browser}"
mode=ask
case "${1:-}" in --read) mode=read; shift;; --close) mode=close; shift;; esac
question="${1:-}"
if [[ $mode != close && -z "${question//[[:space:]]/}" ]]; then sed -n '2,6p' "$0" >&2; exit 2; fi
args=$(python3 -c 'import json,sys; print(json.dumps({"mode":sys.argv[1],"q":" ".join(sys.argv[2].split()),"wait":int(sys.argv[3])}))' "$mode" "$question" "${WAIT:-50}")
out=$("$EGO" nodejs 2>&1 <<JS
const A = $args;
$(cat "$(dirname "$(readlink -f "$0")")/ask.js")
JS
) || { printf '%s\n' "$out"; exit 1; }
printf '%s\n' "$out"
case "$out" in
  *MUSE_STATUS=done*|*MUSE_STATUS=closed*) exit 0;;
  *MUSE_STATUS=login*) exit 3;;
  *MUSE_STATUS=pending*) exit 4;;
  *) exit 5;;
esac
