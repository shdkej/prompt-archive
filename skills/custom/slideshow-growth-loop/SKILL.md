---
name: slideshow-growth-loop
description: 6장 앵커 슬라이드쇼(틱톡·인스타 릴스)를 기획·생성·오버레이(한국어 자막 4종세트·영문 틱톡 스타일)하고, Postiz 없이 우리 지표 도구(metric-readout + PostHog/agent-metrics)와 댓글·이탈 메모로 4사분면(SCALE/FIX_CTA/FIX_HOOK/RESET) 피드백 루프를 돌린다. "슬라이드쇼 마케팅", "틱톡 6장 카드", "래리 방식 숏폼", "슬라이드 성과 피드백" 요청에 사용한다. 단순 지표 스냅샷 판독은 metric-readout, 미니멀 모으기 릴스 대본은 minimal-collection-reels, 제목·키워드만 뽑을 때는 keyword-title을 쓴다.
---

# 슬라이드쇼 그로스 루프 (slideshow-growth-loop)

**생성(1번 앵커 → 6장) → 오버레이(KR 자막 4종 / EN 틱톡) → 수동 드래프트 발행 → 피드백 판독(`metric-readout` + 전환 + 정성 메모) → 다음 편 1개 수정**을 하나의 루프로 돌리는 스킬이다. Postiz·RevenueCat·유료 자동 발행 없이 우리 이미지 도구(`image-generator`)와 우리 지표 체계(`metric-readout`, `agent-metrics`/PostHog)로 동작한다.

**목차** · [경계](#경계) · [절차](#절차) · [스크립트](#스크립트) · [승인과 보안](#승인과-보안) · [검증](#검증)

## 경계

| 요청 | 이 스킬 | 다른 스킬 |
| --- | --- | --- |
| 6장 앵커 슬라이드쇼 기획·이미지·오버레이·피드백 루프 | ✅ | |
| 누적 지표 스냅샷 일반 판독(게시글·스레드 등) | | `metric-readout` |
| 제목·첫 줄·해시태그 후보만 뽑기 | | `keyword-title` |
| 미니멀 모으기 오브제 세로 영상 대본 | | `minimal-collection-reels` |
| 릴스 10가지 공통 기준·시각 톤 확인 | 함께 적용 | `VISUAL_MEDIA.md#인스타그램-릴스` |

## 절차

### 1. 대상·언어·스타일 확정
- 제품/계정, 핵심 문제, 전환 지표(예: PostHog `deed_saved`·가입·신청), 언어(`kr`/`en`)를 정한다.
- 한국어는 기본으로 사용자 **자막 4종세트**(`plain`·`note`·`reverse`·`pixel`, 정본 `video-automation/web/templates/presets.json`)를 쓴다. 영문 글로벌 틱톡은 `en-tiktok`(상단 안전영역·흰 글씨+검정 외곽선)을 쓴다.
- 세부 6장 서사·훅 공식·자막 배치 규칙은 [references/slide-playbook.md](references/slide-playbook.md)를 따른다.

### 2. 6장 이미지 생성 (1번 앵커 우선)
- **1번 슬라이드만 먼저 생성**해 장소·조명·인물·소품·상단 35% 깔끔한 여백을 확인한다.
- **2~6번 슬라이드는 1번 완성 이미지를 레퍼런스로 지정**해 동일 구도·공간 일관성을 유지한다.
- 이미지 안에 AI 생성 텍스트·로고·워터마크를 넣지 않는다.
- 초기 이미지 톤이 맞지 않으면 발행 전에 2~3회 프롬프트를 먼저 고정한다(게시 전 피드백).

### 3. 오버레이 렌더링 + 시각 검수 (필수)
- `scripts/render_slides.mjs`로 1024×1536 PNG 6장과 `contact-sheet.png`(3×2 검수 시트)를 만든다.
- **렌더 후 반드시 이미지 파일(`contact-sheet.png` 또는 개별 PNG)을 직접 열어 확인한다.**
  - 1슬라이드 2~3줄 이내, 외톨이 1단어 줄바꿈 금지
  - 피사체 얼굴·핵심 소품과 자막 겹침 금지
  - 틱톡/릴스 상단 10%·하단 20% UI 안전영역 침범 금지
- 겹침이나 폰트 폴백이 보이면 줄바꿈·`anchorY`·폰트 크기를 조정해 재렌더한다.

### 4. 반자동 발행 (수동 승인 경계)
- 이 스킬은 외부 SNS에 자동 게시하지 않는다.
- 완성 PNG 6장 + 캡션(질문형 첫 줄·해시태그 최대 5개)을 로컬 산출물로 건네고, 사용자가 앱에서 **트렌딩 음원을 직접 붙여** 드래프트/게시한다.
- 게시 직후 다음 24h 관측 절대 시각을 미리 기록한다.

### 5. 성과 피드백 루프 (24h 같은 창 + 전환 + 정성 메모)
- 게시 후 24h(±2.4h) 시점에 **같은 화면**에서 조회수(`views`)와 전환 지표(예: PostHog `deed_saved`, `signup`)를 `metric-readout` long CSV에 기록한다.
- 각 게시물의 훅 문구·카테고리(한/영 자유)·CTA·댓글 반응·이탈 추정 메모를 `hooks.json`([assets/hooks-template.json](assets/hooks-template.json))에 남긴다.
- `scripts/feedback_loop.py`를 실행해 `metric-readout` 판독 결과와 4사분면 진단을 얻는다.
- 세부 판정 기준(중앙값 기준선, `판단 보류` 강등 규칙, 한 번에 1개만 변경)은 [references/feedback-rules.md](references/feedback-rules.md)를 따른다.
- 리포트의 승자/패자 패턴과 댓글·이탈 메모를 읽고 **다음 편에서 바꿀 요소 딱 1개**만 바꿔 2단계로 돌아간다.

## 스크립트

### 오버레이 + 3×2 시트 렌더
```bash
node <skill-dir>/scripts/render_slides.mjs --plan plan.json [--fonts-dir /path/to/fonts] [--contact-sheet contact-sheet.png]
```
- 입력 형식: [assets/plan-template.json](assets/plan-template.json) (`mode`: `"kr-4style"` 또는 `"en-tiktok"`).
- 의존성: Node 18+와 `sharp` (`SHARP_PATH` 환경변수 또는 로컬 설치 경로 지정 가능). `node-canvas` 네이티브 빌드는 필요 없다.
- 한국어 4종 폰트(`Pretendard-Light.ttf`, `Pretendard-Regular.otf`, `noto-kr.ttf`, `Galmuri11.ttf`)는 `--fonts-dir` 또는 `FONTS_DIR`로 주입한다.

### 성과 피드백 판독 (`metric-readout` 연동)
```bash
python3 <skill-dir>/scripts/feedback_loop.py snapshots.csv \
  --hooks hooks.json \
  --conversion-metric deed_saved \
  --window 24 \
  --min-n 3 \
  --format md
```
- `metric-readout/scripts/readout.py`를 그대로 호출하므로 누적 합산·null=0·시점/화면 혼용 오류를 자동으로 차단한다(입력 오류 시 exit 2).
- `--format json`으로 구조화 출력을 받을 수 있다.
- `--out report.md`를 주면 리포트를 파일로 저장한다.

## 승인과 보안

- API 키·토큰·개인 스냅샷·원본 캡처는 Git 저장소나 이 스킬 폴더에 저장하지 않는다. 작업 폴더나 `outputs/managed/YYYY-MM-DD/<task-id>/`를 사용한다.
- 자동 크론·자동 게시·계정 대행 활동은 사용자 명시 승인 없이 설정하지 않는다.
- `판단 보류` 단계에서는 결과를 확정 성과처럼 보고하지 않고 `신호`로만 다룬다.

## 검증

```bash
python3 -m unittest discover -s <skill-dir>/scripts -p 'test_*.py' -v
node --check <skill-dir>/scripts/render_slides.mjs
```
