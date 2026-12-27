# 추출 계약 (에이전트가 배치 파일을 채우는 규칙)

에이전트는 이 단계에서 **순수 함수**다. 입력 파일의 `items[].text`와 `title`만 근거로 쓴다. 웹 검색·브라우저·기억·다른 배치의 내용을 쓰지 않는다. 결과는 `verify`가 0/1로 판정하고, 통과하지 못한 행은 리포트에 들어가지 않는다.

## 배치 (`batch_NN.input.json`, `retry_01.input.json`)

입력의 `output_file` 이름으로 **같은 폴더**에 JSON을 쓴다. 입력의 모든 `source_id`에 정확히 한 행씩 답한다. 빠진 ID는 DLQ로 간다.

```json
{
  "items": [
    {
      "source_id": "입력의 source_id 그대로",
      "is_relevant": true,
      "author_role": "end_user | builder | vendor | unclear",
      "signal_type": "pain_point | feature_gap | pricing_complaint | workaround",
      "wtp_level": "none | implicit | explicit",
      "exact_quote": "입력 text(또는 title)에서 한 글자도 바꾸지 않고 복사한 1~2문장",
      "target_persona": "불편을 겪는 구체적 사용자군, 없으면 null",
      "persona_basis": "quoted | inferred",
      "current_workaround": "원문에 나온 현재 임시방편, 없으면 null",
      "summary_ko": "핵심 문제와 제품화 힌트, 120자 이내",
      "theme_category": "입력 theme_categories의 key 하나",
      "theme_key": "kebab-case 영문 슬러그, 예: notion-too-complex",
      "theme_label_ko": "테마 한국어 이름, 40자 이내",
      "buildable_by_solo": "yes | no",
      "solo_reason_ko": "1인 빌드 가능 여부의 이유, 60자 이내"
    },
    { "source_id": "…", "is_relevant": false, "author_role": "builder", "note_ko": "무슨 글인지와 관련 없다고 본 이유, 80자 이내" }
  ]
}
```

### 판정 규칙

- `is_relevant: true`는 **작성자 본인이 겪는** 미충족 문제·불만·대안 탐색·임시방편이 원문에 있을 때만. 뉴스 요약, 홍보, 성공담, 단순 질문 없는 정보글은 `false`.
- 입력에 `topic`이 있으면 **그 주제와 맞는 글만** `true`다. 본인이 겪는 불편이어도 주제 밖이면(예: 집중·습관 주제에서 회사 동료 갈등, 전세보증금, 사칭 전화) `false`로 두고 `note_ko`에 "주제 밖"이라고 적는다. 주제에 속하는 앱의 리뷰는 요금·로그인·오류 불만도 주제 안으로 본다.
- 입력의 약 30%는 규칙 정규식과 무관한 **무작위 표본**이다. 대부분 `false`가 정상이며, 억지로 신호를 찾지 않는다. 이 표본으로 소스별 실제 신호 비율을 잰다.
- `is_relevant: false`인 행에는 `note_ko`를 한국어 한 문장으로 쓴다. 사용자가 전체 글 목록에서 뺀 이유를 보고 직접 다시 판단한다. 영어 글이면 무슨 내용인지 알 수 있게 쓴다. 빠져도 행이 실패하지는 않는다.
- `author_role`은 **모든 행**에 쓴다. 글의 목적으로 정한다.
  - `end_user`: 자기가 겪는 문제를 말한다. 창업자가 자기 사업의 고충(고객 확보 등)을 말해도 여기다.
  - `builder`: 자기가 만든 제품·프로젝트를 소개하거나 출시한다("I built", "Show HN", "만들었습니다", "소개합니다").
  - `vendor`: 판매·영업·광고가 목적이다.
  - `unclear`: 판단할 근거가 없다.
  - `builder`·`vendor` 글은 관련 신호여도 수요가 아니라 **공급 동향**으로 집계된다.
- `buildable_by_solo`: 한 사람이 3개월 안에 팔 수 있는 해결책을 만들 수 있으면 `yes`. 기업 영업, 규제 인허가, 하드웨어, 대규모 데이터·네트워크 효과가 필요하면 `no`. `solo_reason_ko`에 이유를 한 줄로 쓴다.
- `theme_category`: 입력 `theme_categories`의 `key` 중 하나만 쓴다. 맞는 것이 없으면 `other`. 목록 밖의 값은 실패한다. 이 분류로 주를 넘어 수요를 센다.
- `exact_quote`: 번역·요약·줄임표·따옴표 추가 금지. 공백·대소문자 차이만 허용된다. 한국어 10자, 영어 20자 이상, 400자 이하.
- `wtp_level: explicit`: 돈을 내겠다/냈다/구독을 끊었다를 **인용문 안에서** 말할 때만. 인용문이 지불 표현 정규식과 맞지 않으면 코드가 `implicit`로 내린다.
- `persona_basis`: 원문에 사용자군이 직접 나오면 `quoted`, 추론이면 `inferred`(리포트에 "추정" 표시).
- `theme_key`: `theme_category` 아래의 세부 문제다. 입력의 `theme_hints`에 같은 문제가 있으면 **그 키를 재사용**한다. 새 문제일 때만 새 키를 만든다. 테마는 "같은 해결책으로 풀릴 문제" 단위로 묶는다.
- `url` 필드를 쓰지 않는다. URL·작성일·점수는 코드가 `source_id`로 붙인다. `url` 필드가 있으면 그 행은 실패한다.
- 재시도 파일(`retry_01`)에는 `previous_errors`가 있다. 사유를 보고 고친다. 재시도는 한 번뿐이다.

## YouTube 공백 (`yt_gaps.input.json`) {#youtube-gaps}

검색어별로 `question_comments`를 보고, **댓글 2개 이상이 묻거나 요구하는데 영상들이 다루지 않았을 것 같은 주제**를 찾는다. 확신이 없으면 비워 둔다.

```json
{
  "items": [
    {
      "query": "입력의 query 그대로",
      "topic_keyword": "인용된 모든 댓글 본문에 그대로 들어 있는 짧은 키워드 (예: 세금계산서)",
      "comment_ids": ["ytc_…", "ytc_…"],
      "note_ko": "어떤 실행법·도구가 비어 있는지 120자 이내"
    }
  ]
}
```

코드는 다음을 모두 만족할 때만 통과시킨다.

1. 서로 다른 댓글 2개 이상이 그 검색어에 속하고, 각 댓글 본문에 `topic_keyword`가 실제로 있다.
2. 그 검색어 영상들의 자막·제목·설명에 `topic_keyword`가 0회 나온다.
3. 자막이 하나도 없으면 "미판정"으로 따로 표시한다.

키워드는 댓글에 실제로 쓰인 표기 그대로 고른다. 동의어로 바꾸면 1번에서 탈락한다.
