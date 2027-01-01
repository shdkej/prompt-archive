# 인스타그램 릴스의 화면과 가림 영역

미니멀 모으기 시청본과 표지는 세로 1080×1920, 9:16으로 만든다. 영상은 30fps로 출력한다. 같은 비율이어도 전체 릴스 재생, 피드·프로필 미리보기, 광고 CTA가 붙은 화면에서 보이는 면적은 달라질 수 있다.

일반 릴스는 사용자가 공유한 앱 화면을 기준으로 중앙 4:5 크롭과 우측 반응 버튼을 함께 고려한다. 1080×1920에서 중앙 4:5로 잘랐을 때 보이는 범위는 y=285~1635다. 시리즈 기본값으로 글자는 x=65~1015, y=300~1560 안에 두고, y=1000 아래에서는 x=928부터 시작하는 오른쪽 버튼 열을 비워 둔다. 기기와 앱 상태에 따라 겹치는 범위가 달라질 수 있다.

첫 컷의 제품명·연도는 본문 자리(가운데 x=540, y=1404)에 Pretendard Regular 43px, #111로 적는다. 사퍼 최종본의 본편 배경은 너비 72%까지 흰색이고 오른쪽 끝에서 #f7f7f7이 된다. 커버의 사진 영역과 엔딩은 전체가 흰 배경이다.

가운데 정렬한 80px 제목은 의미 단위로 두 줄까지 쓴다. 일반 컷은 제목 아래에 사진을 바로 놓고, 사진 아래 설명과 회차 사이에 사퍼 최종본에서 쓰던 1px 회색선(#c4c4c4)을 둔다. 1080px 기준 x=152부터 776px 길이다. 엔딩의 회차 위에도 같은 굵기와 색을 사용한다. 회차의 첫 위치는 y=1500이다. 미디어 띠(1080×608)는 화면 정중앙(y=656~1264, 중심 y=960)에 둔다. 제목·설명 위치를 바꿀 때도 띠의 중심은 옮기지 않는다. 전면 사진 컷은 손이나 사물이 가려지지 않는 곳에 자막을 놓는다. 실제 배치는 `assets/layout.json`을 따른다.

광고용으로도 납품할 때는 Meta의 릴스 동영상 광고 기준(위 14%, 아래 35%, 좌우 각 6% 여백)에 맞춘 별도 배치를 검수한다. [Meta Ads Guide · Instagram Reels video](https://business-auth.facebook.com/business/ads-guide/update/video/instagram-reels/outcome-engagement/post) · [Instagram 도움말 · 릴스 크기와 비율](https://help.instagram.com/1038071743007909)

첫 화면과 가장 긴 자막, 설명컷의 전환 전후, 마지막 컷을 뽑아 안전 상자를 겹쳐 본다. 360px 너비에서 제목·자막을 읽고 글리프 잘림과 회차 겹침을 확인한다. 이 안내선은 검수본에만 넣는다. 미리보기에서 문제가 생기면 제목 줄바꿈, 설명 길이, 피사체 구도 순으로 고친다.

## 다음 편에 적용

스킬의 `assets/`에서 일반 컷용 `ReelFrame.jsx`, 엔딩용 `EndCTA.jsx`, 두 컴포넌트가 공유하는 `layout.json`을 함께 가져온다. `layout.json`이 실제 좌표와 색상 정본이다. Remotion의 1080×1920 컴포지션에서 Pretendard를 로드한 뒤 아래처럼 감싼다.

```jsx
<ReelFrame
  title={episode.title}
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

기본 컷은 중앙 미디어를 가로 끝까지 펼친다. 전면 사진 컷에서는 사진이 1080×1920 전체를 채우도록 크롭하고, 핵심 동작과 자막의 대비를 실제 화면에서 확인한다. 긴 제목은 두 줄을 기준으로 자간과 줄바꿈을 확인한다. 같은 제목이 고정돼 있어도 각 컷의 그림·두 줄 설명은 바꿀 수 있다. 별도 자막 트랙이 필요한 편집본에서는 `hideCaption`을 켜고 편집 앱에서 같은 좌표에 자막을 놓는다.


엔딩은 질문과 본문만 쓴다. 회차 표시와 그 위 구분선은 넣지 않으므로 `episode`를 전달하지 않는다.

```jsx
<EndCTA title={ending.question} body={ending.copy} />
```

`EndCTA`의 `edit`를 켜면 흰 배경판만 출력한다. 편집기에서는 제목·본문을 `layout.cta`의 위치에 텍스트로 올린다. 일반 컷의 `hideCaption`은 본문·방백용이므로 제목과 회차까지 편집할 클린 영상은 미디어 레이어만 렌더한다.

## MP4 인코딩·호환 표준

인스타그램 릴스·틱톡·iOS 사진 앱에서 업로드가 거부되거나 중간 컷이 잘리지 않도록, 모든 최종 MP4는 아래 인코딩 계약을 지킨다.

### 필수 인코딩 규격

| 항목 | 기준 | 이유 |
|---|---|---|
| 해상도 · 프레임 | `1080×1920`, `30fps`, `SAR 1:1` (`DAR 9:16`) | 세로 9:16 표준, 비정수 프레임률(VFR) 방지 |
| 비디오 코덱 | `H.264` (`libx264`, `-profile:v high -level:v 4.0`, `-tag:v avc1`) | iOS·인스타·틱톡 전 기기 하드웨어 디코더 호환 |
| 색공간 · 범위 | `yuv420p`, **TV(limited) 범위 `bt709`** (`yuvj420p` 풀레인지 금지) | 색 틀어짐 및 모바일 업로더 거부 방지 |
| 키프레임 · 비트레이트 | `-g 60 -keyint_min 30 -sc_threshold 0`, `-crf 18 -maxrate 8M -bufsize 16M` | 2초 키프레임 간격·플랫폼 상한 준수 |
| 컨테이너 | `mp4`, `-movflags +faststart` | 스트리밍 재생 및 모바일 즉시 인식 |
| **오디오 트랙 (필수)** | 내레이션·음원이 없어도 **무음 `AAC-LC 48kHz 스테레오` 트랙 포함** | 비디오 단독(`-an`) MP4는 인스타그램·iOS 업로더에서 거부될 수 있음. 0dB 무음 트랙을 넣으면 업로드가 통과되고 앱의 `사운드 추가`도 그대로 동작함 |

### 세그먼트 병합 규칙

Remotion 출력물·실사 클립·정지 사진 세그먼트를 하나로 합칠 때는 `-f concat` demuxer(`-c copy` 포함)를 쓰지 않는다. 세그먼트 간 타임베이스(`tbn`)·색범위(`yuvj420p` vs `yuv420p`)·오디오 유무가 다르면 첫 세그먼트 뒤가 잘린 채 성공 코드로 끝날 수 있다. 대신 `filter_complex`로 전 컷을 정규화해 병합한다.

```bash
ffmpeg -y \
  -i seg_01.mp4 -i seg_02.mp4 ... \
  -f lavfi -i anullsrc=channel_layout=stereo:sample_rate=48000 \
  -filter_complex "[0:v]fps=30,scale=1080:1920,setsar=1,format=yuv420p[v0];[1:v]fps=30,scale=1080:1920,setsar=1,format=yuv420p[v1];[v0][v1]concat=n=2:v=1:a=0,setparams=color_primaries=bt709:color_trc=bt709:colorspace=bt709:range=tv[vout]" \
  -map "[vout]" -map "2:a" \
  -c:v libx264 -profile:v high -level:v 4.0 -preset medium -crf 18 -maxrate 8M -bufsize 16M \
  -g 60 -keyint_min 30 -sc_threshold 0 -pix_fmt yuv420p -tag:v avc1 -r 30 \
  -c:a aac -b:a 128k -ar 48000 -ac 2 -shortest \
  -movflags +faststart out.mp4
```

### 출고 전 6항목 검증 (`ffmpeg -i`)

최종 MP4 전달 전 아래 6가지를 출력 문자열에서 직접 확인한다.

1. `Duration`이 모든 컷 길이의 합과 일치하는가(±0.1초 이내)
2. `Video: h264 (High) (avc1`인가
3. `yuv420p(tv, bt709, progressive)`인가(`yuvj420p`·`unknown` 없음)
4. `1080x1920 [SAR 1:1 DAR 9:16]`, `30 fps`인가
5. `Audio: aac (LC) (mp4a`, `48000 Hz, stereo` 트랙이 존재하는가
6. Tailscale 시사 URL에서 `Range: bytes=0-1023` 요청 시 `HTTP 206`으로 응답하는가
