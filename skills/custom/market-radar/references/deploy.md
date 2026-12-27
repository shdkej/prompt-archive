# 배포와 크론 등록

대상은 OpenClaw가 도는 별도 서버다. 2026-12 기준 문서상 후보는 `oracle-arm-2`(`/home/ubuntu/workspace`)이다. 아래 경로는 그 서버를 가정한 예시다. 실제 사용자·경로·OpenClaw 버전을 서버에서 먼저 확인한다.

**승인 경계**: 크론 등록·발송 채널 지정·API 키 발급과 저장은 사용자 승인 후에만 한다. 이 문서는 절차일 뿐 실행 허가가 아니다.

## 1. 코드

스킬은 `prompt-archive`의 `skills/custom/market-radar`에 있다. 서버에서 `git pull --ff-only`로 갱신한다. 카탈로그 연결(`scripts/setup.sh --targets openclaw --apply`) 후 OpenClaw의 공용 스킬로 보인다.

```bash
SKILL=/home/ubuntu/workspace/prompt-archive/skills/custom/market-radar
```

## 2. 가상환경과 데이터 폴더

가상환경과 운영 데이터는 저장소 밖, 소유 워크스페이스에 둔다.

```bash
python3 -m venv /home/ubuntu/workspace/market-radar/venv
/home/ubuntu/workspace/market-radar/venv/bin/pip install -r "$SKILL/requirements.txt"
mkdir -p /home/ubuntu/workspace/market-radar/data/config
cp "$SKILL/targets.example.yaml" /home/ubuntu/workspace/market-radar/data/config/targets.yaml
```

`youtube-transcript-api`는 선택이다. 데이터센터 IP는 자막 요청이 자주 막힌다(`IpBlocked`). 막혀도 제목·설명·댓글로 진행된다.

## 3. 비밀값

`/home/ubuntu/workspace/market-radar/.env`(권한 600)에 둔다. 값은 로그·리포트·채팅에 쓰지 않는다.

| 키 | 용도 | 없을 때 |
| --- | --- | --- |
| `GOG_YOUTUBE_API_KEY` | YouTube Data API v3 (`targets.yaml`의 `api_key_env`) | YouTube 소스 건너뜀 |
| `REDDIT_CLIENT_ID`, `REDDIT_CLIENT_SECRET` | Reddit script 앱 OAuth (선택) | Arctic Shift 공개 아카이브로 수집 (`reddit_backend: auto`) |
| `MARKET_RADAR_AUTHOR_SALT` | 작성자 해시 솔트(임의 긴 문자열) | 기본 솔트 사용(비권장) |

YouTube 할당량: 검색어 1개당 약 110유닛(검색 100 + 영상·채널·댓글). 검색어 3개 기준 주 1회 약 340유닛이며 일 한도 10,000 안이다.

PNG 변환에는 headless Chrome이 필요하다(`google-chrome`·`chromium`을 PATH에서 찾고, 다른 경로면 `MARKET_RADAR_CHROME`으로 지정한다). Pretendard가 설치돼 있지 않으면 기본 산세리프 글꼴로 나온다.

## 4. 수동 1회 실행

크론 등록 전에 한 번 손으로 돌려 본다.

```bash
cd "$SKILL"
export MARKET_RADAR_HOME=/home/ubuntu/workspace/market-radar/data
export MARKET_RADAR_ENV_FILE=/home/ubuntu/workspace/market-radar/.env
PY=/home/ubuntu/workspace/market-radar/venv/bin/python
$PY -m market_radar collect
# 에이전트가 agent_tasks의 파일을 references/extract-contract.md대로 채운다
$PY -m market_radar verify      # 종료 코드 10이면 retry_01을 채우고 다시
$PY -m market_radar report
```

클러스터마다 `clusters/<클러스터>/reports/<주>.md`가 렌더되고 `clusters/<클러스터>/state/run_history.jsonl`에 한 줄이 생기면 성공이다. 첫 주는 경쟁사 페이지 기준선만 저장하므로 diff가 0건이다.

## 5. OpenClaw 크론 (승인 후)

먼저 서버에서 `openclaw cron add --help`로 현재 플래그를 확인한다. 등록 후 `openclaw cron list --all --json`으로 재조회해 일정·실행 에이전트·발송 설정을 대조한다. 확인용으로 예약 작업을 실행하거나 외부 발송하지 않는다.

- 일정: 매주 일요일 04:00, 시간대 `Asia/Seoul` (cron `0 4 * * 0`). 서버 기본 시간대가 UTC면 시간대 옵션을 반드시 지정한다.
- 실행 에이전트: 공용 스킬을 읽을 수 있는 에이전트 하나. 영구 감시기를 따로 만들지 않는다.
- 발송: 사용자가 승인한 채널 하나에 요약 줄, A4 한 장 PNG, 판정한 글 전체 목록 PDF를 보낸다. 마크다운 전문은 서버 파일 경로로 남긴다.
- 메시지(payload) 예시:

```text
market-radar 스킬로 이번 주 모든 클러스터의 리포트를 만든다.
작업 폴더 /home/ubuntu/workspace/prompt-archive/skills/custom/market-radar,
MARKET_RADAR_HOME=/home/ubuntu/workspace/market-radar/data,
MARKET_RADAR_ENV_FILE=/home/ubuntu/workspace/market-radar/.env,
python은 /home/ubuntu/workspace/market-radar/venv/bin/python.
SKILL.md의 "크론 실행 절차" 1~4단계를 순서대로 수행하고,
report가 끝나면 클러스터마다 clusters/<클러스터>/reports/<주>.png(A4 한 장 요약 이미지)와
<주>.posts.pdf(판정한 글 전체 목록)를
승인된 Slack 채널에 message(action="upload-file")로 1회씩 올린다. 실패하면 그 사실을 답에 적는다.
최종 답은 report가 출력한 요약 줄만 적는다. 설정 파일은 수정하지 않는다.
```

## 6. 되돌리기

- 크론: `openclaw cron` 목록에서 이 작업만 비활성화하거나 삭제한다.
- 데이터: `MARKET_RADAR_HOME` 폴더를 통째로 보관하거나 지우면 된다. 저장소와 다른 스킬에는 영향이 없다.
- 한 주를 다시 돌릴 때는 `collect --force --week 2026-W51`을 쓴다. seen·테마·이력은 그 주 몫만 교체된다.
