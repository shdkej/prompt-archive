# Sam Samuel Design System · Spatial Type

이 문서는 Sam Samuel의 **색상·서체·대비 수치, 컴포넌트와 검증 규칙**을 관리한다. 대상·약속·가치·말투는 [BRAND.md](BRAND.md), 화면의 분위기·배치·상호작용 방향은 [DESIGN.md](DESIGN.md)를 따른다. 다른 공통 문서에는 구현 값을 복제하지 않고 해당 절을 연결한다.

**OpenPencil 통합 원본** · `MIMO.fig`의 페이지 순서는 ‘브랜드 아이덴티티’, ‘디자인 시스템’, ‘한 장의 종이’, ‘조명 · 라이트’, ‘조명 · 다크’다. 미니멀컬렉터의 디자인시스템 페이지에서 같은 예시를 두 테마로 조작할 수 있다. [웹에서 예시 보기](https://minimalcollector.com/guides/design.html) · [통합 MIMO.fig · Tailscale](https://sam-pc.taile5637.ts.net/brand/mimo/MIMO.fig) · [디자인 시트](https://sam-pc.taile5637.ts.net/brand/mimo/spatial-type.png) · [브랜드 시트](https://sam-pc.taile5637.ts.net/brand/mimo/MIMO.png) · 로컬 정본 `outputs/managed/2026-12-07/local-mimo-brand-sheet/{MIMO.fig,spatial-type.png,MIMO.png}`

**목차**

- [사용 원칙](#사용-원칙)
- [Hallmark 라이트 프로필](#hallmark-라이트-프로필)
- [디자인 정의](#디자인-정의)
- [Spatial Type](#spatial-type)
- [자유도 프레임워크](#자유도-프레임워크)
- [설계 원칙](#설계-원칙)
- [UX 실행 규칙](#ux-실행-규칙)
- [순환 UX 패턴](#순환-ux-패턴)
- [조작 피드백](#조작-피드백)
- [상태 변형](#상태-변형)
- [컬러 토큰](#컬러-토큰)
- [타이포그래피](#타이포그래피)
- [간격과 곡률](#간격과-곡률)
- [전통 컴포넌트](#전통-컴포넌트)
- [제품 패턴](#제품-패턴)
- [모션](#모션)
- [아이콘과 미디어](#아이콘과-미디어)
- [컴포넌트 계약](#컴포넌트-계약)
- [마이크로카피](#마이크로카피)
- [접근성](#접근성)
- [대시보드 레이아웃](#대시보드-레이아웃)
- [검증 체크리스트](#검증-체크리스트)
- [벤치마크](#벤치마크)

## 사용 원칙

- 이 문서는 범용 기반이다. 각 앱은 계승하되, **유연** 항목은 제품 맥락에 맞게 재해석할 수 있다.
- **고정** 항목은 모든 프로젝트가 계승한다. 라이트 모드를 기본으로 하고, 모드별 팔레트·서체·대비의 정본은 아래 [컬러 토큰](#컬러-토큰)·[타이포그래피](#타이포그래피)·[접근성](#접근성) 절이다.
- 외부 스타일 제안이 고정 항목과 충돌하면 이 문서를 우선한다.
- 디자인 작업 전에는 `BRAND.md`, `DESIGN.md`, 이 문서와 함께 **통합 원본 `MIMO.fig`**(`spatial-type.png`·`MIMO.png` 포함)를 먼저 실제로 열어 확인한다.
- 웹 페이지·앱·대시보드·OpenPencil 시트·템플릿·비공개 웹 시사 페이지 등 모든 화면 UI는 `MIMO.fig`와 이 문서의 흑백 스튜디오 팔레트(`--canvas: #ffffff`, `--studio-shade: #f2f2f2`, `--ink: #000000`)를 기본으로 삼는다. 과거 개별 작업물이나 임시 시사 페이지에 남아 있던 미색·회백색·베이지 배경(`#faf7f0`, `#ecece4`, `#eeeee7`, `#f6f5f0`, `#f3f3f1` 등)을 참고하거나 UI 배경 정본으로 복제하지 않는다. (`DESIGN.md`의 `warm cream`은 정물 사진 촬영 배경에만 한정한다.)

## Hallmark 라이트 프로필

Hallmark는 새 디자인 정체성을 만들거나 화면을 자동 생성하는 도구가 아니라, Sam Samuel 화면을 다듬는 **보조 검토 도구**로만 쓴다.

- 허용 범위는 `audit`(코드 무수정 진단)과 `study`(참고 화면에서 구조·타이포 위계·색 역할을 추출)다. 결과는 개선 후보와 근거일 뿐, 디자인 정본이 아니다.
- 사용 전에는 반드시 `BRAND.md` → `DESIGN.md` → 이 문서를 읽는다. 충돌하면 이 세 정본이 우선이며, Spatial Type, semantic token, Pretendard, 라이트 기본, 접근성, 사용자 주도권을 보존한다.
- `study`는 픽셀 복제·유료 템플릿 재현을 하지 않는다. 추출한 원리는 Spatial Type의 읽는 순서, 흑백 스튜디오 톤, 전경 객체의 쓰임로 재해석하고 채택·기각 근거를 남긴다.
- `audit`은 우선순위 개선 목록만 낸다. 실제 반영 전에는 5초 테스트, semantic token, 접근성, 모바일 320/375/414/768px, 데스크톱 렌더를 다시 검증한다.
- 기본 build/redesign, catalog/custom theme, 테마·매크로구조·내비게이션·푸터 순환, Hallmark 토큰·로그·스탬프의 영구 반영, 브랜드 팔레트·폰트·정보 구조·카피의 일괄 교체는 금지한다. 구조 폐기가 필요한 redesign은 사용자의 별도 승인을 받는다.
- Hallmark가 만드는 소문자 `design.md`는 이 문서나 `DESIGN.md`를 대체하지 않으며, 자동 정본으로 읽지 않는다.

## 디자인 정의

모든 화면에 적용하는 **디자인 철칙**은 **1. 공간감, 2. 정보의 위계, 3. 자연 요소**다. 시트 자체도 철칙과 대표 장면 → 조작 예시 → 세부 규격과 출처의 순서로 읽히게 한다.

제품 디자인의 정의와 레퍼런스 해석은 [Spatial Type과 세 철칙](DESIGN.md#spatial-type)을 따른다. 아래 표는 이를 화면에 구현할 때의 레이어와 상태를 정의한다.

## Spatial Type

AI 디자인 브리프에는 **Spatial Type — Full-bleed 3D artwork with editorial typography and frosted-glass controls**라고 쓴다. 대표 장면의 3D 아트워크는 Canvas에 둔다. 선택 가능한 아이콘과 작품은 그 앞에 놓고, 선택한 뒤 읽을 메모나 상세 데이터는 같은 장면 위에 연다.

### 레이어 모델

| 레이어 | 역할 |
| --- | --- |
| 0 · Canvas | 대표 장면에서는 3D 아트워크를 화면 가장자리까지 채운다. 흰 바탕에 중성광을 비추고 그림자로 피사체의 부피와 거리를 드러낸다. 사진을 감상하는 화면에서는 사진 속 원근을 살린다. |
| 1 · Typography Rail | 상단 제목, 현재 상태, 날짜, 문장형 내비게이션, 다음 행동을 표시한다. |
| 2 · Focus Field | 현재 작업이나 콘텐츠가 잠시 머무는 중심 영역이다. |
| 3 · Context Objects | 사진, 영상, 차트, 메모, 링크, 진행 상태, 장소 정보를 담는다. |
| 4 · Action Prompt | 문장으로 다음 행동을 제안한다. |

기본 장면:

```text
Idle      입체 배경 앞에 핵심 문장과 주요 행동이 보이고, 상세는 닫혀 있음
Focus     선택할 대상이나 조작부의 경계가 선명해짐
Reveal    이미지나 정보가 서서히 나타남
Explore   여러 객체가 공간적 간격을 유지하며 등장
Complete  상세가 닫히고 원래 위치에서 결과나 다음 행동을 확인
```

### Spatial Type 컴포넌트 분류

Button, Card, Modal을 고르기 전에 텍스트, 공간, 맥락 객체, 상호작용 순서로 설계한다.

**Text Components**

- `DisplayText`: 화면의 핵심 문장
- `PrimaryQuestion`: 사용자가 지금 답해야 하는 질문
- `CurrentState`: 현재 상태
- `ContextLabel`: 시간, 출처, 위치 같은 보조 좌표
- `SupportingCopy`: 판단을 돕는 짧은 설명
- `PromptText`: 다음 행동 제안
- `CommandText`: 사용자 명령 또는 입력
- `QuoteText`: 기억할 문장

**Spatial Components**

- `TextAnchor`: 텍스트를 기준으로 위치를 잡는 기준점
- `FocusField`: 현재 주의를 모으는 공간
- `RevealSurface`: 콘텐츠가 나타나는 투명한 표면
- `SpatialShelf`: 보조 객체가 잠시 머무는 가장자리 공간
- `AmbientLayer`: 배경의 빛과 깊이
- `DepthPlane`: 앞뒤 레이어
- `ObjectAnchor`: 객체 위치 기준

**Context Object Components**

`ImageObject`, `VideoObject`, `MemoryObject`, `DataObject`, `QuoteObject`, `ReferenceObject`, `ProgressObject`

객체 계약 예시:

```yaml
object:
  type: image
  source: travel/istanbul-01
  anchor: headline
  visibility: on-demand
  reveal: fade-scale
  dismiss: tap-outside
  depth: 2
  maxWidth: 420px
```

**Interaction Components**

- `Summon`: 필요할 때 콘텐츠를 공간으로 불러낸다.
- `Peek`: 전체를 열지 않고 일부만 보여준다.
- `Reveal`: 숨은 객체를 선명하게 드러낸다.
- `Dismiss`: 객체를 다시 공간으로 흡수한다.
- `Expand`: 객체를 더 크게 본다.
- `Focus`: 주의를 한 영역으로 모은다.
- `Scrub`: 시간이나 순서를 훑는다.
- `Cycle`: 다음 장면으로 넘긴다.
- `Confirm`: 중요한 결정을 확정한다.

### 투명 객체 규칙

**Glassmorphism**은 배경 위에 뜨는 조작부나 상세 패널에 적용한다. 뒤쪽 피사체의 윤곽은 유리 너머로 흐리게 비치고, 앞쪽 글자와 아이콘은 선명하게 읽혀야 한다.

반투명 카드, 둥근 사각형, blur, 그림자를 모든 요소에 일괄 적용하지 않는다.

- 투명도는 정보의 중요도를, border는 객체의 상태를 나타낸다.
- blur는 깊이를 구분할 때만, shadow는 떠 있는 상태를 보여줄 때만 쓴다.
- surface는 콘텐츠가 나타나는 순간에만 생성한다.

객체 상태:

```text
idle     보이지 않거나 거의 투명
peek     일부만 표시
focus    선명하게 표시
active   콘텐츠와 행동 표시
dismiss  다시 공간으로 흡수
```

## 자유도 프레임워크

| 영역 | 고정 | 유연 |
| --- | --- | --- |
| 제품 디자인 | Spatial Type의 공간감·정보 위계·자연 요소 | 장면의 대상과 주요 행동 |
| 텍스처 | 유리 모달의 배경 블러, 조작부의 눌림·포커스 피드백 | 그림자, 표면 처리, 세부 수치 |
| 컬러 | semantic 토큰, 흑백 스튜디오 톤 기본 | 사진의 조명, 제품 고유 상태색 |
| 타이포 | Pretendard, 역할 기반 spatial type scale | 구체 사이즈 |
| 간격 | 토큰 기반 그리드 | 값과 단계 수 |
| 곡률 | 용도별 radius 토큰 | 구체 px |
| 컴포넌트 | 핵심 8종, 접근성 | variant, API, 시각 표현 |
| 제품 패턴 | 역할, 접근성, 승격 기준 | 조합, 밀도, 배치 |
| 마이크로카피 | 동반자, 행동 유도, 간결 | 실제 문구 |
| 접근성 | WCAG AAA 목표, 키보드, 시맨틱 | 없음 |

## 설계 원칙

구조 판단은 [디자인 원칙](DESIGN.md#디자인-원칙)과 [화면 규칙](DESIGN.md#화면-규칙)을 따른다. 구현할 때 그리드·섹션 순서·내비게이션 위치·화면 전환은 제품 맥락에 맞게 조정하되, semantic 토큰 구조와 접근성 규칙은 유지한다.

## UX 실행 규칙

### 정제된 화면 구성

- 한 화면에서 요구하는 주요 행동은 하나다.
- 첫 진입 기준 입력 필드는 1~3개를 기본으로 한다.
- 상세 정보는 접고, 먼저 `상태 / 다음 행동`만 보여준다.
- 홈은 모든 정보를 모은 대시보드가 아니라 현재 상태판이다.

### 사용자 주권

- 사용자가 선택, 수정, 거절, 되돌리기를 할 수 있어야 한다.
- AI 결과는 판정문이 아니라 검토 가능한 관점, 요약, 제안으로 표현한다.
- 자동 제안에는 수정·거부 경로를 둔다.

### 시각적 위계

핵심 문장, 다음 행동, 세부 정보의 순서가 화면을 축소해도 읽혀야 한다.

- 5초 안에 가장 중요한 메시지가 보여야 한다.
- 한 화면의 주인공은 하나다.
- 모든 요소를 같은 무게로 배치하지 않는다.
- 크기, 굵기, 대비, 여백, 위치, 그룹핑, 깊이, 움직임을 조합해 보는 순서를 설계한다.
- 설계 순서: 컨셉 -> 설계 -> 구도 -> 배치 -> 색감.
- 여백은 장식이 아니라 관계를 표현하는 구조다.

### 점진적 완성

- 핵심 뼈대부터 만들고 피드백으로 정제한다.
- 빠르게 시도하고 안 되는 방법을 제거한다.
- 처음부터 캘린더 연동, 상세 통계, 긴 히스토리, 소셜 공유, streak, 수십 개 태그를 넣지 않는다.

### 복잡성의 환원

- 내부 로직이 복잡해도 사용자에게는 직관적으로 마무리된 경험을 준다.
- 깊은 이해는 복잡함이 아니라 명료함으로 드러난다.

## 순환 UX 패턴

적용 여부는 [DESIGN.md의 미니멀·균형·순환 원칙](DESIGN.md#1-미니멀-균형-순환을-화면-문법으로-만든다)에서 판단한다. 선택한 단계는 다음 계약으로 구현한다.

- `Capture`: 최소 입력을 우선한다.
- `Reflect`: 원본보다 짧은 패턴과 관찰을 먼저 제안한다.
- `Rebalance`: 실제 비교할 두 축이 있을 때만 쓴다.
- `Next`: 이어갈 가치가 있는 흐름에서 다음 행동을 남긴다.
- `Return`: 재방문이 유용한 제품에서만 직전 시작점을 우선 노출한다.

컴포넌트 후보:

- `One Primary Button`: 화면의 메인 버튼은 하나.
- `Progressive Disclosure`: 원본, 히스토리, 설정은 필요할 때 연다.
- `Small Input`: 입력 영역은 넉넉하게, 필드는 적게.
- `Balance Bar`: 2축 쌍만. 3개 이상은 보조 상태 칩으로 분리.
- `Tilt Indicator`: 점수보다 기울기를 말한다.
- `Pair Cards`: 관계를 쌍으로 보여준다.
- `Loop Ring`: 루프의 현재 위치를 보여준다.
- `Next Handle`: 세션 끝에 남기는 다음 행동 한 줄.
- `Resume Card`: 재진입이 핵심인 제품에서만 쓴다.

<a id="warm-tool"></a>

## 조작 피드백

버튼의 눌림, 입력 필드의 경계, 포커스 표시로 지금 손댈 수 있는 위치와 동작의 결과를 보여준다. 강도는 뒤쪽 배경과 앞쪽 조작부 사이의 거리에 맞춘다.

고정 원칙:

- 그림자는 낮은 불투명도의 중성 흑색을 사용한다. 표면 바로 아래가 가장 짙고 거리가 멀어질수록 옅어진다.
- 버튼은 누를 수 있는 물리적 피드백을 가진다.
- 입력 필드는 오목한 리세스 느낌을 가질 수 있다.
- 표면은 깨끗하되 그림자로 깊이를 만든다.
- 다크 모드의 페이지와 장면 바깥 여백은 순검정(`#000000`)이며 활자는 흰색이다. 물체 가까운 바닥에는 반사광을 옅게 남기고, 물체가 닿는 자리는 그보다 어둡게 표현한다. 반사광은 바깥 여백으로 갈수록 사라진다.
- 넓은 배경에는 미세한 명도 변화를 준다.

기본 배경 그래디언트:

```css
--gradient-surface: linear-gradient(
  180deg,
  var(--color-surface) 0%,
  var(--color-bg) 50%,
  var(--color-surface-hover) 100%
);
```

### 라이트·다크 조명 예시

‘디자인 시스템’ 페이지에는 라이트·다크 Spatial Type 시트가 나란히 있다. 웹에서 테마를 바꾸면 디자인 철칙, 종이 장면, 유리 모달, 버튼, 토큰, 레퍼런스를 담은 시트 전체가 함께 바뀐다. ‘한 장의 종이’는 같은 각도에서 낮의 잎 그림자와 밤의 간접광을 비교한다. [Spatial Type 다크 시트 보기](https://minimalcollector.com/guides/design.html?theme=dark#spatial)

전시·음악·서재·집중 예시의 라이트 배경은 흰색 `#FFFFFF`다. 바닥은 무채색 접지 그림자만 받고, 조명 고유의 색은 작품과 버튼에 남긴다. ‘조명 켜짐’은 선택한 페이지 테마 안에서 광원만 켜고 끈다.

Spatial Type 시트의 버튼 표에는 같은 ‘작품 보기’를 기본·보조·포커스·비활성으로 표시한다. 기본은 검정(`#000000`) 바탕에 흰 라벨을 쓴다. 전시·음악·서재·집중의 조명 표현은 각 예시 화면의 주요 버튼에 적용한다. [디자인 시스템에서 보기](https://minimalcollector.com/guides/design.html?theme=dark#spatial)

## 상태 변형

모든 인터랙티브 컴포넌트는 기본 상태를 가진다.

| 상태 | 느낌 |
| --- | --- |
| default | 안정된 표면 |
| hover | 떠오르는 느낌 |
| active | 눌리는 느낌 |
| disabled | 비활성 |

Form 계열은 `focus`, `error`를 추가한다. loading 상태에서는 버튼 너비가 흔들리면 안 된다.

## 컬러 토큰

semantic 토큰만 사용한다.

```css
:root {
  --canvas: #ffffff;
  --surface: rgba(255, 255, 255, 0.62);
  --surface-strong: rgba(255, 255, 255, 0.82);
  --studio-shade: #f2f2f2;
  --modal-glass: rgb(255 255 255 / 44%);
  --modal-backdrop-blur: 5px;
  --modal-glass-blur: 18px;
  --studio-shadow: 0 6px 24px rgba(0, 0, 0, 0.08);
  --accent-sky: #BBD4E7;
  --accent-butter: #ECDBA6;
  --ink: #000000;
  --ink-secondary: #4a4a4a;
  --ink-muted: #707070;
  --line-soft: rgba(0, 0, 0, 0.12);
  --focus: var(--ink);

  --color-bg: var(--canvas);
  --color-surface: var(--surface);
  --color-surface-hover: var(--surface-strong);
  --color-text-primary: var(--ink);
  --color-text-secondary: var(--ink-secondary);
  --color-text-muted: var(--ink-muted);
  --color-primary: var(--ink);
  --color-danger: #c44536;
  --color-success: #2d5a27;
  --color-warning: #d4a026;
  --color-border: var(--line-soft);
  --color-border-focus: var(--focus);
  --color-overlay: rgba(0, 0, 0, 0.18);
}

[data-theme="dark"] {
  --canvas: #000000;
  --focus: #ffffff;
  --color-bg: var(--canvas);
  --color-surface: #242424;
  --color-surface-hover: #303030;
  --color-text-primary: #f5f5f5;
  --color-text-secondary: #b8b8b8;
  --color-text-muted: #999999;
  --color-primary: #f5f5f5;
  --color-danger: #e05545;
  --color-success: #4a9e42;
  --color-warning: #e8b84a;
  --color-border: rgba(255, 255, 255, 0.08);
  --color-border-focus: var(--focus);
  --color-overlay: rgba(0, 0, 0, 0.6);
}
```

규칙:

- 기본은 흰 바탕과 검은 활자다. 옅은 회색 음영으로 스튜디오 조명의 깊이를 표현한다.
- Sky와 Butter는 사용자가 고른 ‘Sky + Butter’ 견본에 인쇄된 HEX 값이다. 두 색은 선택 표시처럼 작은 포인트에만 쓴다. 기본 배경, 그림자, 주요 버튼 면과 키보드 포커스 링은 무채색으로 유지한다. 포인트 옆에 글자나 기호로 상태를 밝힌다.
- `--ink`와 `--ink-secondary`를 포함한 텍스트 조합은 [접근성](#접근성)의 명암비 기준으로 검증한다.
- `--ink-muted`는 필수 정보를 담는 일반 텍스트에 쓰지 않는다. 시간·출처·비활성 보조 정보처럼 중요도가 낮은 메타에만 쓴다.
- 주요 버튼은 검은 면과 흰 글자로, 보조 버튼은 흰 면과 검은 글자로 표현한다.
- 오류·성공·경고는 기능적 상태색과 문구를 함께 쓴다.

## 타이포그래피

Pretendard 단일 폰트를 쓴다.

```css
font-family: 'Pretendard Variable', 'Pretendard', -apple-system, BlinkMacSystemFont, system-ui, sans-serif;
```

**Editorial typography**는 활자의 역할에 따라 크기와 위치를 정한다. 피사체 옆 여백에 핵심 문장을 가장 큰 평면 활자로 놓고, 설명과 출처는 더 작은 활자로 배치한다.

| 토큰 | 역할 | 권장 크기 | 굵기 |
| --- | --- | --- | --- |
| hero-statement | 화면의 핵심 문장 | 48-72px | 600-700 |
| primary-question | 사용자가 답할 질문 | 28-40px | 600 |
| current-state | 현재 상태 | 18-24px | 500-600 |
| supporting-copy | 판단 보조 문장 | 16-20px | 400 |
| action-prompt | 다음 행동 제안 | 14-16px | 500-600 |
| context-label | 시간·출처·위치 | 11-13px | 400-600 |
| temporal-meta | 날짜·진행·보조 좌표 | 11-13px | 400 |

규칙:

- `hero-statement`는 화면당 최대 1개.
- 큰 텍스트와 작은 메타 텍스트 사이의 대비로 좌표를 만든다.
- `context-label`만으로 주요 정보를 전달하지 않는다.
- `font-display: swap` 필수.
- 굵기는 400, 500, 600, 700만 사용한다.
- viewport width에 따라 폰트 크기를 스케일하지 않는다.

### 문장 단위 줄바꿈

Spatial Type에서 줄바꿈은 브라우저의 우연한 결과가 아니라 **문장 편집의 일부**다. `word-break: keep-all`만으로는 조사·어미가 고립되거나 의미가 이어지는 구가 갈라지는 문제를 막을 수 없으므로, 화면의 핵심 문장은 의미 단위 컴포넌트로 작성한다.

우선순위:

1. 쉼표·마침표·접속 전환점 뒤에서 끊는다.
2. 문장의 의미 단위가 함께 이동하도록 묶는다.
3. 조사·어미·고유명사·짧은 수식어가 혼자 다음 줄에 남지 않게 한다.
4. 아주 좁은 화면에서만 의미 단위 내부의 자동 줄바꿈을 허용한다.

권장 구현:

```html
<h1 class="display-copy">
  <span class="display-copy__unit">이미지를 다시 보고,</span>
  <span class="display-copy__unit">짧게 남겨 두세요.</span>
</h1>
```

```css
.display-copy {
  max-inline-size: 760px;
  word-break: keep-all;
  overflow-wrap: normal;
  line-break: strict;
  text-wrap: balance;
}

.display-copy__unit {
  display: inline-block;
  white-space: nowrap;
}

@media (max-width: 560px) {
  .display-copy__unit {
    display: block;
    white-space: normal;
  }
}
```

금지:

- 문장 전체에 `white-space: nowrap`을 걸어 작은 화면에서 넘치게 만들기
- `&nbsp;`를 남발해 모든 폭에서 같은 줄을 강제하기
- 핵심 카피를 의미 확인 없이 브라우저 자동 줄바꿈에만 맡기기
- 조사·어미 앞뒤에 임의의 `<br>`을 넣기

의미 단위가 컨테이너보다 길어지는 경우에는 `nowrap`을 유지한 채 넘치게 두지 말고, 더 작은 의미 단위로 다시 편집한다. `nowrap`은 문장 전체가 아니라 짧은 단위를 보호하기 위한 구현이다.

검수 시 데스크톱·태블릿·모바일에서 쉼표 기준의 의도한 흐름인지, 조사·어미가 앞말과 붙어 있는지, 한 단어만 고립되지 않는지, 실제 렌더에서 잘림·넘침이 없는지를 확인한다.

## 간격과 곡률

간격은 토큰으로 관리한다.

| 토큰 | 값 | 용도 |
| --- | --- | --- |
| xs | 4px | 아이콘-텍스트 사이 |
| sm | 8px | 관련 요소 간 |
| md | 16px | 카드 내부 |
| lg | 24px | 그룹 간 |
| xl | 32px | 섹션 간 |
| 2xl | 48px | 페이지 상하단 |

곡률:

| 토큰 | 값 | 용도 |
| --- | --- | --- |
| radius-sm | 6px | 버튼, 입력, 뱃지 |
| radius-md | 10px | 카드, 드롭다운 |
| radius-lg | 16px | 모달, 바텀시트 |
| radius-full | 9999px | 아바타, 태그 |

카드는 8px 안팎을 기본으로 하되, 기존 제품 시스템이 다르면 그 시스템을 따른다. 과한 라운딩으로 장난감처럼 보이면 실패다.

## 전통 컴포넌트

주요 행동에는 Button, 입력에는 Input·Select·InputGroup, 같은 장면에서 여는 상세에는 Modal을 쓴다. Toast·Badge는 상태를 알리고 Card는 한데 다룰 대상의 범위를 표시한다. 각 컴포넌트의 위치와 비중은 장면의 읽는 순서에 맞춘다.

행동 규칙:

- 버튼 견본에는 기본·보조·키보드 포커스·비활성을 나란히 둔다. 포커스는 배경과 대비되는 외곽선과 간격으로 식별한다.
- 모달은 Glassy Dashboard의 유리 표면을 기준으로 한다. 뒤 장면에는 5px 배경 블러를, 흰색 44%의 모달 면에는 18px 배경 블러를 적용한다. 제목·본문·하단 중앙 닫기는 선명하게 유지한다. 모달을 피사체와 겹쳐 배경의 큰 윤곽이 비치는지 확인한다. 배경 블러 미지원 또는 투명도 줄이기 설정에서는 불투명 표면으로 대체한다. 닫으면 모달을 연 버튼으로 포커스를 돌린다.
- Button은 `<button>`을 사용한다. loading 시 너비를 고정한다.
- Input은 `<label>`과 연결한다. placeholder는 label을 대체하지 않는다.
- 모바일에서 입력칸, 버튼, 링크를 누르거나 연속으로 탭할 때 화면 배율을 유지한다. 입력·선택·텍스트 영역의 실제 글자 크기는 16 CSS px 이상으로 두고, 문서와 스크롤 가능한 모달의 탭 동작에는 `touch-action: manipulation`을 사용한다. 스크롤과 두 손가락 확대는 허용한다.
- Select는 키보드 탐색을 지원한다.
- Modal은 focus trap, ESC 닫기, `role="dialog"`, `aria-modal="true"`를 갖는다.
- **닫기 버튼**은 모든 디자인에서 화면 하단 중앙에 고정한다. 작은 원형 ×의 지름과 실제 터치 영역을 모두 44px 이상으로 확보하고 하단 여백은 `max(14px, env(safe-area-inset-bottom))`으로 둔다. 버튼에는 대상을 밝힌 접근성 이름을 부여한다. 감상 창은 Escape와 바깥 배경 클릭으로도 닫을 수 있게 한다. 저장·삭제를 확인하는 버튼은 해당 행동의 이름을 유지한다.
- **연속 탐색**에서는 이전·닫기·다음을 왼쪽·가운데·오른쪽 고정 슬롯에 둔다. 설명과 이미지는 조작부와 분리해 스크롤한다. 첫 항목의 이전과 마지막 항목의 다음은 같은 자리에 비활성 상태로 둔다. 검수할 때는 한 번 기록한 화면 좌표를 반복해서 눌러 처음부터 끝까지, 다시 처음까지 이동하는지 확인한다.
- Toast는 3~5초 표시, 최대 동시 3개.
- Badge는 짧게 쓰고 색만으로 의미를 전달하지 않는다.
- Card는 반복 아이템, 모달, 실제로 프레임이 필요한 도구에만 쓴다.
- 페이지 섹션을 카드처럼 감싸는 방식은 기본값이 아니다.

## 제품 패턴

반복되는 화면 조합은 제품 패턴으로 승격한다. 아래 중 2개 이상이면 문서화한다.

- 여러 제품이나 화면에서 반복된다.
- 첫 행동, 저장, 승인, 복귀 같은 전환을 담당한다.
- 빈 상태, 오류, 권한, 로딩처럼 품질을 좌우한다.
- AI/자동화의 판단을 사용자가 이해하거나 거절하는 표면이다.
- 운영자가 매일 쓰는 화면이라 밀도와 동선 일관성이 필요하다.

기본 패턴과 필수 규칙:

- `AppShell / Navigation`: PageHeader, Topbar, Sidebar, MobileBottomNav, BackAction. 현재 위치, 대표 액션 1개, 안전한 귀환 경로가 보여야 한다.
- `Status / Ops Surface`: StatusDot, MetricPill, HealthBadge, ActivityFeed, TreeRow. 색만으로 상태를 말하지 말고, 원인이나 다음 행동으로 이어준다.
- `Data & List Interaction`: SearchBox, FilterBar, Tabs, SortableRow, CompactTable, LoadMore. 모바일에서는 핵심 필드 3개 이하를 우선 노출하고, table은 비교·스캔이 핵심일 때만 쓴다.
- `Creation Flow`: FormSection, DraftPanel, PreviewPanel, DiffPreview, InspectorSheet, ConfirmDialog. 공개·외부 반영 작업은 작성 -> 미리보기/차이 확인 -> 영향 범위 확인을 기본으로 한다.
- `State Components`: Empty, Loading, Error, Permission, Offline, DirtyState. 빈 상태는 다음 행동 1개, 로딩은 레이아웃 점프 방지, 에러는 원인·재시도·대체 경로를 제공한다.
- `AI / Result Surface`: ResultCard, ReasonBlock, LimitationNote, Accept/Edit/Retry. 결론·근거·한계를 분리하고, 사용자가 저장·수정·거절·다시 시도할 수 있어야 한다.
- `Content / Card-News`: EditorialCard, CoverCard, StepCard, GalleryViewer, ThreadDraftBlock. 관찰 -> 인사이트 -> 적용 후보가 보존되어야 하며, 긴 문장은 카드나 문단을 나눈다.
- `Spatial Type Surface`: TypographyRail, FocusField, ContextObject, ActionPrompt, RevealSurface, MemoryObject. 사용자가 보는 첫 화면, 여행/기억/콘텐츠 화면, 홈페이지, 창작 도구에서는 이 패턴을 먼저 검토한다.
- `Character / 3D Context`: 배경에서 부피와 원근을 만드는 조형물은 Canvas에, 사용자가 고르거나 회전할 수 있는 대상은 전경 객체에 둔다. WebGL·이미지 시퀀스·스크롤 연동은 그 움직임이 대상의 형태나 상태를 이해하는 데 쓰일 때 선택한다.

운영 화면은 조용하고 밀도 있게 만든다. 랜딩처럼 큰 히어로와 장식 카드로 풀지 않는다. 홈페이지는 프레임·피드·카드의 반복을 줄이고, 배경과 콘텐츠가 하나의 장면으로 이어지게 설계한다.

홈페이지에서는 위 범용 패턴을 기본 적용하지 않는다. AppShell, 카드, 피드형 메타 정보는 사용자의 다음 행동에 꼭 필요할 때만 제한적으로 쓰며, 배경과 콘텐츠의 융화를 해치면 제거한다.

## 모션

모션은 기다려주는 느낌을 만든다. 불필요한 지연은 금지다.

| 토큰 | 값 | 용도 |
| --- | --- | --- |
| motion-fast | 120~160ms | hover, icon, focus |
| motion-base | 180~240ms | sheet, toast, row expand |
| motion-slow | 280~360ms | page reveal, modal |
| press-scale | 0.97~0.99 | 버튼/카드 눌림 |
| hover-lift | 1~3px | 클릭 가능한 표면 |

`prefers-reduced-motion`에서는 위치 이동과 scale을 줄이고 opacity 또는 instant state로 대체한다.

## 아이콘과 미디어

- 아이콘은 lucide를 기본으로 쓴다.
- familiar symbol이 있는 버튼은 텍스트보다 아이콘을 우선한다.
- 낯선 아이콘은 tooltip 또는 `aria-label`을 제공한다.
- 사진은 실제 맥락을 보여줄 때 쓴다.
- 흐릿한 분위기용 stock-like 이미지는 금지한다.
- 스크린샷은 제품 판단이나 before/after를 보여줄 때 쓴다.
- 빈 상태 이미지는 장식보다 시작 예시가 우선이다.

## 컴포넌트 계약

제품 패턴을 코드로 만들 때 최소 계약을 남긴다.

```ts
type ComponentContract = {
  role: string;
  requiredProps: string[];
  variants: string[];
  states: Array<"default" | "hover" | "active" | "disabled" | "focus" | "error" | "loading">;
  accessibility: string[];
  forbidden: string[];
};
```

각 패턴 또는 구현에는 다음을 포함한다.

- 역할
- 필수 props
- 최소 variant
- 필요한 states
- accessibility
- forbidden
- 실제 화면에 가까운 예시 1개

## 마이크로카피

말투는 [BRAND.md의 톤앤매너](BRAND.md#톤앤매너), 화면 카피의 판단은 [DESIGN.md의 카피와 톤](DESIGN.md#카피와-톤)을 따른다.

- 버튼은 "확인"보다 "저장하기"처럼 행동을 구체화한다.
- 빈 상태에는 다음 행동 1개를 둔다.

## 접근성

WCAG AAA를 목표로 하며 아래 기준은 고정이다.

- 일반 텍스트 명암비는 7:1 이상을 목표로 한다. `--canvas`와 `--ink`·`--ink-secondary` 조합을 포함해 실제 배경·모드에서 확인한다.
- `--ink-muted`는 일반 텍스트에 쓰지 않는다. 이 토큰만으로 핵심 상태, 질문, 행동을 전달하면 실패다.
- 컬러만으로 의미 전달 금지.
- 모든 인터랙티브 요소는 Tab으로 도달 가능해야 한다.
- 포커스 인디케이터는 명확해야 한다.
- 스크린리더 호환은 필수다. 이름, 역할, 상태가 보조기술에 전달되어야 한다.
- `prefers-reduced-motion` 대응 필수.
- 버튼 견본에는 기본·보조·키보드 포커스·비활성을 나란히 둔다. 포커스는 배경과 대비되는 외곽선과 간격으로 식별한다.
- 모달은 Glassy Dashboard의 유리 표면을 기준으로 한다. 뒤 장면에는 5px 배경 블러를, 흰색 44%의 모달 면에는 18px 배경 블러를 적용한다. 제목·본문·하단 중앙 닫기는 선명하게 유지한다. 모달을 피사체와 겹쳐 배경의 큰 윤곽이 비치는지 확인한다. 배경 블러 미지원 또는 투명도 줄이기 설정에서는 불투명 표면으로 대체한다. 닫으면 모달을 연 버튼으로 포커스를 돌린다.
- Button은 `<button>`, Input은 `<label>` 연결, Modal은 `role="dialog"`와 focus trap, Toast는 `role="status"` 또는 `role="alert"`를 사용한다.

## 대시보드 레이아웃

Desktop 1440x900 기준:

- Sidebar: 260px 고정.
- Main: header 72px + content padding 32px.
- 하단 복합 영역: 주요 차트 fill + 활동 리스트 360px.

Mobile 402px 기준:

- Sidebar는 제거하고 하단 플로팅 탭바로 전환한다.
- Metric card는 2x2 grid, gap 12px.
- 차트와 활동 리스트는 세로 스택.
- 탭바는 floating pill + 상단 fade.

## 검증 체크리스트

완료 전 반드시 확인한다.

- 이번에 구현할 요소와 상태마다 세 디자인 정본에서 적용할 기준을 찾았는가?
- 첫 화면에서 5초 안에 목적, 주인공, 다음 행동이 보이는가?
- semantic 토큰 외 하드코딩 컬러가 없는가?
- spacing/radius가 토큰 체계를 따르는가?
- 축소한 화면에서도 핵심 문장과 다음 행동을 먼저 찾고, 세부 수치는 나중에 읽을 수 있는가?
- 자연에서 가져온 빛·형태·재료의 특징이 화면에서 보이는가?
- 변경한 모달을 각각 실제 진입점에서 열었는가? 배경 윤곽이 비치는지, 글과 닫기 버튼이 선명한지 확인하고 모달 면과 그 뒤 배경에 브라우저가 최종 적용한 색상·투명도·블러를 기준값과 대조한다. 배포가 작업에 포함되면 배포 주소에서 확인하고, 결과에는 확인한 창과 상태를 적는다.
- loading/empty/error/disabled/focus 상태가 있는가?
- 모바일에서 가로 넘침, 텍스트 겹침, 터치 영역 문제가 없는가?
- 모바일의 일반 화면과 모달에서 입력 포커스·연속 탭 전후 화면 배율이 같은가? 두 손가락으로는 확대할 수 있는가?
- 데스크탑에서 위계와 밀도가 맞는가?
- 접근성 대비, aria, keyboard, reduced motion을 확인했는가?
- 홈페이지라면 프레임, 기기 목업, 피드형 부가 UI, 반복 카드가 없는가?
- 홈페이지라면 배경과 콘텐츠가 하나의 장면으로 융화되는가?
- 첫 화면에서 배경과 전경의 거리가 보이고, 핵심 문장과 주요 행동을 찾을 수 있는가? 선택한 뒤에는 해당 대상의 세부만 열리는가?
- 투명 객체가 형태가 아니라 역할로 정의되어 있는가?
- 깊이를 입체 배경과 중성 음영으로 표현하고, Sky와 Butter를 작은 포인트에만 썼는가?
- Hallmark를 썼다면 `audit` 또는 `study`의 보조 범위만 지켰고, 결과가 문장의 읽는 순서·선택 가능한 객체·하나의 주요 행동을 강화하는가?
- Hallmark 제안이 기존 semantic token·Pretendard·라이트 팔레트와 실제 데이터만 보존하는가?
- Hallmark 제안은 모바일 320/375/414/768px, 키보드·focus·reduced motion까지 실제 화면에서 검증했는가?
- 공개/배포 화면이면 라이브 URL에서 실제 반영을 확인했는가?

## 벤치마크

- Braun: 잘 만들어진 도구의 촉감
- 교보문고: 따뜻한 공간감
- 츠타야: 큐레이션된 흐름
- Notion: 빈 상태와 콘텐츠 중심 UI
- Linear: 마이크로 인터랙션 품질
- Muji: 철학이 스며든 소재감

### 웹사이트 디자인 레퍼런스

| 무엇을 보고 싶은가 | 찾아볼 곳 |
| --- | --- |
| 비슷한 업종의 사이트들은 첫 화면에서 제품을 어떻게 소개할까? | [Recent (구 Godly) · Websites](https://recent.design/websites) |
| 같은 포트폴리오도 타이포그래피와 그리드에 따라 어떻게 달라질까? | [Siteinspire](https://www.siteinspire.com/)에서 사이트 유형과 스타일을 함께 고른다. |
| 화면 요소를 줄여도 메뉴와 주요 행동을 쉽게 찾을 수 있을까? | [Minimal Gallery](https://minimal.gallery/)에서 간결한 사이트의 여백과 탐색 구조를 살핀다. |
| 수상작에서는 스크롤과 장면 전환을 어떻게 쓰고 있을까? | [Awwwards](https://www.awwwards.com/)에서 수상 사이트를 열어 직접 움직여 본다. |
| 첫 화면이나 가격표처럼 한 섹션만 비교하고 싶다면? | [Curated](https://curated.design/)에서 실제 사이트의 섹션 사례를 찾는다. |

### 제작·상호작용 참고

제품의 목적·기술 구성·접근성 기준에 맞춰 아래 사례에서 필요한 표현만 골라 적용한다.

| 참고 | 사용할 때 | 적용 경계 |
| --- | --- | --- |
| [Animista](https://animista.net/) | CSS 등장·퇴장·눌림 모션의 시간과 가속도 비교 | 생성 CSS는 FreeBSD 라이선스. 필요한 키프레임만 가져오고 reduced motion을 보완한다. |
| [Uiverse](https://uiverse.io/elements) | 버튼·입력·로더·토글 같은 작은 UI 요소의 상태와 표면 표현을 빠르게 탐색 | UI 요소는 MIT 라이선스. 사이트 전체의 색·레이아웃을 복제하지 않고 선택한 요소의 출처와 고지를 보존한다. |
| [React Bits](https://reactbits.dev/get-started/index) | 텍스트 효과부터 애니메이션까지 한 끗 다른 React 상호작용 예제 | 컴포넌트별 런타임·의존성을 확인한다. 정적 Vanilla JS 사이트를 예제 도입만으로 React로 옮기지 않는다. |
| [Watermelon UI](https://ui.watermelon.sh/home) | 완성도 높은 React UI 컴포넌트의 구성과 마감 비교 | 컴포넌트별 의존성과 이용 조건을 확인한다. 예제의 문구·숫자·브랜드 표현은 가져오지 않는다. |
| [Skiper UI](https://skiper-ui.com/components?source=tree) | 모션과 인터랙션까지 구현된 React UI 탐색 | 무료·유료 컴포넌트의 이용 조건을 구분하고, 모션은 reduced motion과 키보드 조작을 보완한다. |
| [shadcn/ui Charts](https://ui.shadcn.com/charts/line#charts) | Line·Bar·Area 등 데이터 시각화 컴포넌트의 기본 구성 | Recharts 기반이다. 색·축·범례는 프로젝트 semantic token과 데이터 시각화 기준에 맞춰 다시 정한다. |
| [Tremor Blocks](https://blocks.tremor.so/) | 대시보드·KPI·차트·테이블 같은 실무 UI 블록 | 블록별 이용 조건과 Tailwind 버전을 확인한다. 예시 지표·숫자는 실제 데이터로 대체한다. |
| [21st.dev](https://21st.dev/community/components) | 커뮤니티가 만든 다양한 React UI를 탐색하고 코드까지 가져올 때 | 작성자·컴포넌트마다 라이선스와 품질이 다르다. 가져온 코드의 출처를 남기고 접근성·의존성을 직접 검토한다. |
| [Aceternity UI](https://ui.aceternity.com/) | React·Tailwind·Motion 기반 컴포넌트와 작은 상호작용 | 무료 컴포넌트와 유료 블록·템플릿의 이용 조건을 구분한다. 예제의 마케팅 문구·숫자는 가져오지 않는다. |
| [Codrops](https://tympanus.net/codrops/hub/tutorials/) | 실제 데모·튜토리얼로 장면 전환, WebGL, Three.js 연출 연구 | 데모별 소스·라이선스·성능을 확인한다. 실험 효과를 제품 완료 품질로 간주하지 않는다. |
| [Cloth Carousel](https://tympanus.net/Demos/ClothCarousel/) · [제작기](https://tympanus.net/codrops/2026/11/17/cloth-posters-webgpu/) · [소스](https://github.com/twotwentytwo-studio/domgl-cloth) | 스크롤·클릭 위치에 반응하는 천의 변형과 손맛 연구 | Nuxt 4·Tailwind 4·GSAP에 DomGL WebGPU·`@alpacka/scroll`을 결합한 물리·셰이더 사례다. 물리는 TypeScript의 `app/cloth/sim.ts`에서 25×33 입자와 XPBD 제약으로 계산하고, `layer.ts`의 WebGPU 셰이더가 곡면·직물 질감·그림자를 그린다. 클릭 지점부터 지연을 달리해 들어 올리고, 정지 시 시뮬레이션·렌더를 멈추며 KTX2를 쓴다. 원 데모는 WebGPU 필수이며 대체 화면이 없으므로 제품에서는 HTML 탐색·키보드·지원 브라우저 경로를 별도로 설계한다. [소스의 라이선스](https://github.com/twotwentytwo-studio/domgl-cloth#license)는 `vendor/domgl`을 독점 소프트웨어로 명시하고 사용·복사·수정·배포 권한을 부여하지 않으므로, 공개 저장소를 자유 재사용 가능한 라이브러리로 취급하지 않는다. |
| [Spline](https://spline.design/) | 장면을 시각적으로 편집하고 상태·이벤트를 구성 | [전체 자체 호스팅 내보내기는 Enterprise](https://docs.spline.design/exporting-your-scene/web/exporting-as-self-hosted-project)다. [코드 내보내기](https://docs.spline.design/exporting-your-scene/web/exporting-as-code)의 애니메이션·이벤트 지원은 Vanilla JS·React에 한정되어 Three.js 내보내기와 다르다. 도입 전 배포 경로와 요금제를 확인한다. |
| [Blender](https://www.blender.org/) | 실루엣·베벨·재질·UV·조명을 갖춘 3D 자산 제작 | 저작 도구이며 웹 런타임을 대체하지 않는다. 모델을 웹에서 쓸 형식·용량으로 내보내고 렌더러에서 다시 확인한다. |
| [Poly Haven](https://polyhaven.com/) | HDRI·PBR 텍스처·모델의 출발점 | [자산은 CC0](https://polyhaven.com/license). 필요한 해상도만 사용하고 다운로드한 자산·원본 URL·변환 내역을 제품 저장소에 기록한다. |
| [GSAP](https://gsap.com/docs/v3/) | 카메라·부품·HTML 상태의 시간 순서와 복귀 동작 구성 | 애니메이션 도구이며 모델링·재질·WebGL 렌더링을 대신하지 않는다. 단순 CSS 전환으로 충분하면 의존성을 추가하지 않는다. |

CSS perspective·그림자·hover 효과와 실제 WebGL 장면을 구분한다. 물체를 돌리고 카메라로 접근하며 부품을 분해하는 요청에는 기하 구조·재질·조명·카메라·상태 복귀가 함께 필요하다. 도구를 더 설치했다는 사실보다 실제 화면의 실루엣, 접촉 그림자, 눌림 반응과 복귀 동작으로 결과를 판단한다.

제품에 3D를 적용하면 데스크톱·모바일에서 기본 장면, 회전, 눌림, 선택, 분해, 복귀를 같은 조건으로 캡처해 비교한다. 기능 검증과 시각 품질 판정은 별도로 기록한다. 특정 제품의 다크 팔레트·3D 주인공 요청은 해당 제품 `DESIGN_SYSTEM.md`에 범위와 근거를 남기며 전역 브랜드 선호로 확대하지 않는다.

검토·제작 지원 스킬은 [공용 스킬 안내](skills/README.md#디자인-지원-스킬)를 따른다. Hallmark는 위의 라이트 프로필 범위에서 보조 검토에 사용하고, OpenPencil은 편집 문서·도구 연결을 확인한 뒤 사용한다.

최종 화면에서 세 철칙을 확인한다. 어느 대상이 앞에 있는지, 무엇을 먼저 읽고 누르는지, 빛·형태·재료에서 어떤 자연 요소를 볼 수 있는지가 분명해야 한다.
