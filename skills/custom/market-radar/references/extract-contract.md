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
      "signal_type": "pain_point | feature_gap | pricing_complaint | workaround",
      "wtp_level": "none | implicit | explicit",
      "exact_quote": "입력 text(또는 title)에서 한 글자도 바꾸지 않고 복사한 1~2문장",
      "target_persona": "불편을 겪는 구체적 사용자군, 없으면 null",
      "persona_basis": "quoted | inferred",
      "current_workaround": "원문에 나온 현재 임시방편, 없으면 null",
      "summary_ko": "핵심 문제와 제품화 힌트, 120자 이내",
      "theme_key": "kebab-case 영문 슬러그, 예: notion-too-complex",
      "theme_label_ko": "테마 한국어 이름, 40자 이내"
    },
    { "source_id": "…", "is_relevant": false }
  ]
}
```

### 판정 규칙

- `is_relevant: true`는 **작성자 본인이 겪는** 미충족 문제·불만·대안 탐색·임시방편이 원문에 있을 때만. 뉴스 요약, 홍보, 성공담, 단순 질문 없는 정보글은 `false`.
- `exact_quote`: 번역·요약·줄임표·따옴표 추가 금지. 공백·대소문자 차이만 허용된다. 한국어 10자, 영어 20자 이상, 400자 이하.
- `wtp_level: explicit`: 돈을 내겠다/냈다/구독을 끊었다를 **인용문 안에서** 말할 때만. 인용문이 지불 표현 정규식과 맞지 않으면 코드가 `implicit`로 내린다.
- `persona_basis`: 원문에 사용자군이 직접 나오면 `quoted`, 추론이면 `inferred`(리포트에 "추정" 표시).
- `theme_key`: 입력의 `theme_hints`에 같은 문제가 있으면 **그 키를 재사용**한다. 새 문제일 때만 새 키를 만든다. 테마는 "같은 해결책으로 풀릴 문제" 단위로 묶는다.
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
