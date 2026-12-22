---
name: weekly-episode
description: 지난 한 주의 노트·대화·커밋·산출물에서 김노즈·미모의 주제와 후킹 문장 후보 5개를 뽑고, 고른 후보를 대본으로 만든다. "주제 후보", "주간 이야기", "주간 브이로그", "이번 주 에피소드", 주간 초안 재생성·수정 요청에 사용한다. 회고 기록은 weekly-review를 쓴다.
---

# 주간 이야기

하루 브이로그의 `제약 + 시계`를 한 주의 `다짐 + 요일`로 바꾼다. 새 메모를 요구하지 않고 이미 쌓인 산출물만 쓴다. 주제를 먼저 고르고, 고른 것만 대본으로 쓴다.

## 실행

```bash
python3 scripts/weekly_episode.py                          # 지난주 후보 5개. 이미 만들었으면 끝낸다
python3 scripts/weekly_episode.py --pick 3                 # 지난주 3번 후보를 대본으로 만든다
python3 scripts/weekly_episode.py --week 2026-W51 --force  # 특정 주 후보를 다시 뽑는다. 그 주 대본은 비워진다
python3 scripts/weekly_episode.py --week 2026-W51 --collect-only  # 근거만 본다
python3 -m unittest discover -s scripts                    # 검사
```

처음 쓰는 PC에는 `~/.config/weekly-episode/private-words.txt`가 필요하다. 이야기에 나오면 안 되는 낱말을 한 줄에 하나씩 적는다. 이 저장소에는 올리지 않는다.

## 흐름

1. 코드가 노트(N)·대화 요약(S)·커밋(C)·파일 수(M)·새 프로젝트(R)·산출물(O)을 모으고 개인정보 줄을 뺀다.
2. `claude`가 도구 없이 [주제 기준](references/topics.md)에 따라 주제·후킹 문장·짧은 근거 요약을 5개 낸다. 자동 실행은 여기까지다.
3. 사용자가 번호를 고르면 `--pick`으로 [대본 기준](references/episode.md)에 따라 한 편을 쓴다. 사용자 대신 고르지 않는다.
4. `outputs/managed/<날짜>/local-weekly-episode-<주>/`와 `~/.local/share/weekly-episode/www/`에 비공개로 저장한다.

단계마다 코드가 근거 번호·날짜·숫자·인용을 대조한다. 틀리면 한 번 고치고, 그래도 틀리면 화면에 표시한다.

일요일 대화 기록이 월요일 00:10에 올라오므로 자동 실행은 월요일 01:20에 만든다. PC가 꺼져 있었다면 켜진 뒤 만든다. 두 번 실패하면 그 주는 멈춘다.

## 알림

`--notify slack:#desk`를 붙이면 후보 화면을 PNG 한 장으로 찍어 `hermes send`로 보낸다. 한 주에 한 번만 보내고, 실패하면 다음 실행에서 다시 보낸다. 세 번 실패하면 멈춘다. PNG는 WSL에서 Windows Chrome으로 만든다.

## 경계

- SNS에 게시하지 않는다. 알림은 사용자가 지정한 비공개 채널로만 보낸다. 사용자가 읽고 고른 뒤 별도로 제작한다.
- 코드 검사는 숫자·날짜·인용만 확인한다. 해석과 인과가 맞는지는 사용자가 읽고 판단한다.
- 콘텐츠 조회수·좋아요는 자동 수집 경로가 없어 다루지 않는다.
- 이야기 구조를 바꾸려면 `references/episode.md`, 후보 고르는 기준은 `references/topics.md`를 고친다.
