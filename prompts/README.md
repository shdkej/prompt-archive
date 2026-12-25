# 프롬프트 보관함

자주 쓰는 프롬프트와 이미지 레퍼런스를 태스크 이름으로 꺼내 씁니다. 저장소 루트에서 실행합니다.

**공개 저장소입니다. 비공개 자료·개인정보·자격증명은 넣지 않습니다.**

## 명령

```bash
python3 scripts/prompt_library.py list
python3 scripts/prompt_library.py get explain-simply
python3 scripts/prompt_library.py add --task my-task --title '제목' --prompt-file prompt.txt \
  [--source 'shdkej.github.io:<경로>' --source-rev <커밋>] [--image <저장소 루트 기준 경로>]
python3 scripts/prompt_library.py check --notes-repo ~/workspace/shdkej.github.io
```

- `get`은 본문만 줄바꿈을 더하지 않고 출력합니다.
- `add`는 이미 있는 task를 덮어쓰지 않습니다. 고치려면 파일을 직접 수정한 뒤 `check`를 실행합니다.
- `--root DIR`은 명령 이름 앞에 씁니다. 기본값은 이 저장소입니다.

## 파일 형식

`prompts/<task>.md` 하나가 태스크 하나입니다. task는 소문자·숫자를 하이픈으로 잇습니다.

```
---
task: my-task
title: 제목
source: prompt-archive:<경로>
source_rev: <커밋>
image: <경로> sha256=<hex>
---
본문
```

`source`, `source_rev`, `image`는 없어도 됩니다. `image`는 여러 줄 쓸 수 있습니다.

`check`는 형식, 빈 본문·중복 본문, 이미지 존재와 내용 변경, 비밀값 패턴, 원문 포함 여부를 봅니다.
`--notes-repo`가 없으면 노트 원문 점검은 건너뛰고 건수를 알려 줍니다.
