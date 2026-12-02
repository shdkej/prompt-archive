# 인스타그램 릴스의 화면과 가림 영역

미니멀 모으기 시청본과 표지는 세로 1080×1920, 9:16으로 만든다. 영상은 30fps로 출력한다. 같은 비율이어도 전체 릴스 재생, 피드·프로필 미리보기, 광고 CTA가 붙은 화면에서 보이는 면적은 달라질 수 있다.

Meta의 Instagram Reels **동영상 광고** 가이드는 핵심 텍스트·로고 등에 위 14%, 아래 35%, 좌우 각 6% 이상의 여백을 권장한다. 이 시리즈는 일반 릴스에도 이 보수적인 기준을 적용한다. 일반 릴스 UI의 고정 픽셀 금지 규격으로 인용하지 않는다. 앱 화면이 바뀌거나 다른 게재 위치를 요청받으면 해당 게재 위치의 최신 안내를 다시 확인한다. [Meta Ads Guide · Instagram Reels video](https://business-auth.facebook.com/business/ads-guide/update/video/instagram-reels/outcome-engagement/post) · [Instagram 도움말 · 릴스 크기와 비율](https://help.instagram.com/1038071743007909)

1080×1920 기준으로 여백을 안쪽으로 올림하면 좌우 65px, 위 269px, 아래 672px다. 왼쪽 위를 원점으로 삼으면 안전 상자는 x=65~1015, y=269~1248이다(오른쪽·아래는 끝 경계). 제목·부제·자막·회차의 글자 끝과 핵심 피사체를 이 안에 둔다. 기본 텍스트 영역은 좌우 여백을 같게 둬 중심축 x=540을 지킨다. 오른쪽 버튼과 겹칠 때는 줄을 바꾸거나 사진의 초점을 옮긴다. 질감과 사진 배경은 가장자리까지 채운다.

첫 화면과 가장 긴 자막, 중간 도해의 완성 화면, 마지막 컷을 뽑아 안전 상자를 겹쳐 본다. 360px 너비에서 제목·자막을 읽고 글리프 잘림과 회차 겹침을 확인한다. 이 안내선은 검수본에만 넣는다. 미리보기에서 문제가 생기면 제목 줄바꿈, 설명 길이, 피사체 구도 순으로 고친다.

## 다음 편에 적용

스킬의 `assets/` 안에 있는 `ReelFrame.jsx`, `layout.json`, `grain.json` 세 파일을 함께 가져온다. `layout.json`이 실제 좌표와 색상 정본이다. Remotion의 1080×1920 컴포지션에서 Pretendard를 로드한 뒤 아래처럼 감싼다.

```jsx
<ReelFrame
  title={episode.title}
  subtitle={shot.subtitle}
  caption={shot.caption}
  fullBleed={shot.fullBleed}
  captionVisible={shot.captionVisible}
  series="미니멀 모으기"
  episode={episode.number}
  total={100}
>
  {shotVisual}
</ReelFrame>
```

기본 컷은 중앙 미디어를 가로 끝까지 펼친다. 전면 사진 컷에서는 사진이 1080×1920 전체를 채우도록 크롭하고, 핵심 동작과 자막의 대비를 실제 화면에서 확인한다. 긴 제목은 두 줄을 기준으로 자간과 줄바꿈을 확인한다. 같은 제목이 고정돼 있어도 각 컷의 부제·그림·두 줄 설명은 바꿀 수 있다. 별도 자막 트랙이 필요한 편집본에서는 `hideCaption`을 켜고 편집 앱에서 같은 좌표에 자막을 놓는다.
