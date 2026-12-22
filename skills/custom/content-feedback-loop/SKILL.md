---
name: content-feedback-loop
description: 릴스·틱톡·유튜브 숏츠·슬라이드쇼 발행 후 24h 같은 창 지표(metric-readout)와 전환(저장·공유·PostHog·가입)·유지율·댓글 메모를 묶어 4사분면(SCALE/FIX_CTA/FIX_HOOK/RESET) 진단과 다음 편 변경점 1개를 도출한다. "발행 후 피드백", "숏폼 성과 루프", "어느 훅을 늘릴지", "댓글·이탈 반영해 다음 편 개선" 요청에 사용한다. 영상·자막 제작은 minimal-collection-reels·fixed-shell-shorts·youtube-explainer-motion, 단순 스냅샷 판독만 필요하면 metric-readout을 쓴다.
---

# 콘텐츠 피드백 루프 (content-feedback-loop)

**발행 메타 기록(`hooks.json`) → 24h 같은 창 지표 수집(`metric-readout`) → 4사분면 진단 + 정성(댓글·유지율·이탈) 종합 → 다음 편 바꿀 것 1개 확정**을 담당하는 발행 후 검증·피드백 전용 스킬이다. Postiz·RevenueCat 없이 우리 지표 도구(`metric-readout`, `agent-metrics`/PostHog)로 동작하며, 릴스·틱톡·유튜브 숏츠·캐러셀 모두 같은 계약으로 연결한다.

**목차** · [경계](#경계) · [절차](#절차) · [스크립트](#스크립트) · [승인과 보안](#승인과-보안) · [검증](#검증)

## 경계

| 요청 | 이 스킬 | 다른 스킬 |
| --- | --- | --- |
| 발행 후 24h 조회·전환/저장·유지율·댓글을 묶어 다음 편 1개 결정 | ✅ | |
| 누적 스냅샷 수치 판독만 단독 수행 | | `metric-readout` |
| 릴스·고정셸·설명컷 제작과 자막 4종 조판 | | `minimal-collection-reels`, `fixed-shell-shorts`, `youtube-explainer-motion` |
| 제목·첫 줄 후보 생성 | | `keyword-title` |
| 몇 편으로 유의성 실험할지 표본·검정 설계 | | `ab-testing` |

## 절차

### 1. 발행 시점 메타 기록 (`hooks.json`)
- 제작 스킬에서 완성본을 발행할 때 [assets/hooks-template.json](assets/hooks-template.json) 형식으로 아래 항목을 1건 남긴다.
  - 필수: `item_id`, `channel`(`instagram`/`tiktok`/`youtube`), `format`(`reels`/`slideshow`/`shorts`/`carousel`), `hook_text`, `hook_category`(한/영 자유), `cta_text`, `subtitle_style`
  - 발행 직후 다음 24h 관측 절대 시각을 함께 적어 둔다.

### 2. 24h 같은 창 수치 수집 (`metric-readout` CSV)
- 게시 후 **24h(±2.4h), 같은 화면**에서 `views`와 핵심 행동 지표 1개(예: `saves`, `shares`, PostHog `deed_saved`, `signup`)를 `metric-readout` long CSV에 기록한다.
- 틱톡/릴스/유튜브 스튜디오에서 확인한 정성·유지율 정보(`viewed_vs_swiped`, `avg_watch_sec`, `retention_dip`, `rewatch_spike`, `comment_notes`)를 `hooks.json`의 해당 `item_id`에 덧붙인다.
- 여러 편을 동시에 올릴 때 72h 창 전체 결제를 모든 글에 중복 더하지 않는다(항목별 고유 귀속이 있는 행만 전환으로 기록).

### 3. 피드백 루프 실행 및 판독
- `scripts/feedback_loop.py`를 실행해 `metric-readout` 판독과 4사분면 진단을 얻는다.
- 세부 판정 기준(계정 중앙값 기준선, `n < min_n` 시 `신호(판단 보류)` 강등, 4사분면 규칙)은 [references/feedback-rules.md](references/feedback-rules.md)를 따른다.
- 결과에서 **다음 편에 바꿀 변수 딱 1개**(훅·CTA·자막 스타일·전환 시점 중 하나)만 고르고 나머지는 고정해 제작 스킬로 넘긴다.

## 스크립트

```bash
python3 <skill-dir>/scripts/feedback_loop.py snapshots.csv \
  --hooks hooks.json \
  --conversion-metric saves \
  --window 24 \
  --min-n 3 \
  --format md
```

- `--conversion-metric`: 핵심 행동 지표명(기본 `deed_saved`; 릴스·미모는 `saves` 또는 `shares`, 전환 미측정이면 `""`).
- `metric-readout/scripts/readout.py`를 내부 호출하므로 누적 합산·`null=0`·시점/화면 혼용 오류는 자동으로 exit 2로 차단한다.
- `--format json`, `--out report.md`를 지원한다.

## 승인과 보안

- API 키·토큰·개인 계정 캡처·실측 CSV는 Git 저장소나 이 스킬 폴더에 넣지 않는다. 작업 폴더나 `outputs/managed/YYYY-MM-DD/<task-id>/`에 보관한다.
- 외부 자동 수집 크론·자동 게시·계정 대행은 사용자 명시 승인 없이 만들지 않는다.
- `판단 보류` 상태에서는 순위나 인과를 단정하지 않고 `신호`로만 보고한다.

## 검증

```bash
python3 -m unittest discover -s <skill-dir>/scripts -p 'test_*.py' -v
```
