# 시각 납품 계약

원본: `shdkej/infinity`의 `INFINITY_OPERATING_RULES.md`(Visual-storytelling direction, Reference-led visual delivery)와 `VISUAL_DELIVERY_CONTRACT.md`. 경로만 관리 산출물 폴더(`outputs/managed/YYYY-MM-DD/<이슈ID>/`, 아래 `<out>`)로 바꿨다.

## 아트 디렉터로 일한다

카드·캐러셀·짧은 시각 서사에서 Infinity는 프롬프트 실행기가 아니라 **아트 디렉터**다. 프레임을 각각의 포스터로 최적화하지 않고 하나의 경험으로 편집한다: 구체적인 삶의 장면으로 시작하고, 관찰과 판단으로 주의를 모으고, 보는 사람이 자기 경험을 놓을 여백을 남긴다.

- 시퀀스는 같은 레이아웃의 반복이 아니라 주의와 감정 압력의 변화로 설계한다. 복잡함 → 집중 → 고요처럼 갈 수 있지만, 정해진 공식이 아니라 소재를 따른다.
- 모든 프레임은 보는 사람이 보고·알고·느끼는 것을 바꿔야 자리를 얻는다. 동기 없는 구도·밀도·카피 리듬·에너지 반복은 개별 프레임이 좋아도 시퀀스 실패다. 의도된 반복만 허용한다.
- 빛·팔레트·질감·시점의 연속성은 지키고, 밀도·프레이밍·속도·침묵은 의도적으로 바꾼다. 후반에는 더 적은 사물·짧은 카피·넓은 여백이 해소를 맡을 수 있다.
- 확정 전에 모든 프레임을 순서대로 한 줄로 놓고 본다. "끝까지 보고 나서 분명한 판단 하나가 남는가?" 아니면 개별 카드를 다듬지 말고 시퀀스를 고친다.

## 두 산출물을 섞지 않는다

| 구분 | `delivery_class` | 허용 | 사용자 납품 |
| --- | --- | --- | --- |
| 사용자용 시안 | `user_preview` | 실제 이미지 생성 또는 편집, 최종 카피 | 가능 |
| 내부 레이아웃 fixture | `internal_scaffold` | Pillow/SVG/placeholder, 검수 문구 | 불가 |

- `LAYOUT ONLY`, `PRIVATE SAMPLE`, `fixture`, `placeholder`, `검수용` 같은 내부 표기는 사용자용 카드의 픽셀·카피·캡션·리포트에 남지 않는다.
- 참조의 형식·구도·타이포·색·질감이 요청의 핵심이면 Pillow/SVG 합성으로 사용자 시안을 대신하지 않는다.
- 코드로 만든 최종 카드가 꼭 필요하면(정확한 도표, 데이터 시각화) `code_native_final_approved: true`와 이유를 남긴다. 사진형 참조의 분위기 재현에는 적용하지 않는다.

## 생성 전 아트 디렉션

`<out>/work/visual-brief.json`을 먼저 만든다. 원본 참조는 `<out>/work/references/`에 읽기 전용 사본과 SHA-256을 남긴다.

```json
{
  "delivery_class": "user_preview",
  "reference_inputs": [
    {"path": "...", "role": "style_and_typography_reference"}
  ],
  "art_direction": {
    "scene": "실제 장면과 오브젝트 밀도",
    "camera": "시점·거리·프레이밍",
    "copy_hierarchy": "훅·메모·본문의 위치와 크기",
    "palette": "정확한 핵심 색과 사용 범위",
    "must_keep": ["..."],
    "must_avoid": ["..."]
  }
}
```

- 제공된 참조는 텍스트 설명으로 바꾸지 않고 생성/편집 도구에 실제 입력으로 넘긴다.
- 카피는 최종 문장으로 고정한다. 임시 제목·가짜 사실을 넣지 않는다.
- 카드마다 장면·구도·오브젝트·텍스트 점유율을, 시퀀스면 앞 카드와 달라지는 이유를 적는다.

## 생성·반복

1. 참조 입력 + 브리프로 첫 렌더를 만든다.
2. 참조와 후보를 나란히 놓고 장면성·타이포 리듬·색·구도·사물 밀도를 비교한다.
3. 핵심 요소가 키워드만 맞고 참조의 시각 언어와 다르면 내보내지 않고 재생성한다.
4. `<out>/work/render-manifest.json`에 `renderer_mode`, SHA-256이 붙은 `reference_inputs`, 생성/편집 도구 요청·응답 영수증, 최종 후보와 후보-참조 비교 이미지, `rendered_copy`, 최종 파일 SHA-256에 묶인 OCR 증거, `iteration_count`, `visual_review`, Red 보고서 경로를 남긴다. 실제로 존재·연결되지 않으면 납품하지 않는다.

## Red PASS 조건

Red는 실제 PNG/JPG를 열어 모두 판정한다.

- 참조 충실도: 참조의 시각 언어가 보이는가. 키워드만 복사한 일반 카드가 아닌가.
- 장면·구도: 브리프의 시점·밀도·금지 요소가 실제로 지켜졌는가.
- 카피·색: 훅/메모/본문 위계와 지정 색 사용 범위.
- 사용자용 완결성: 내부 문구가 없는가.
- 시퀀스: 프레임 간 리듬·연속성·고조와 해소·카피와 이미지 균형·마지막 프레임의 감정 착지. 카드별 통과만으로는 PASS가 아니다.

하나라도 실패면 PASS가 아니다. 납품 전 (Pillow 필요: `python3 -m pip install --user pillow` 또는 Pillow가 있는 venv) `python3 <skill-dir>/scripts/validate_visual_delivery.py --manifest <out>/work/render-manifest.json --require-user-preview`를 통과하고, Red 보고서에 비교 근거와 재생성 횟수를 남긴다. 가독성과 겹침 없음만으로는 PASS가 아니다.

릴스는 추가로 `/home/sam/workspace/prompt-archive/VISUAL_MEDIA.md#영상-체크리스트` 1~7번과 `/home/sam/workspace/prompt-archive/WRITING.md#할-것-11`의 리듬·인지부하·새로움을 대조한다.
