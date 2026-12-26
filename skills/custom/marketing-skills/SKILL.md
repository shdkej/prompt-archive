---
name: marketing-skills
description: 마케팅 스킬 53개(광고·SEO·카피·이메일·가격·런칭·전환율·경쟁사·고객조사 등)의 안내서. 마케팅·성장·판매 관련 작업이면 먼저 이 스킬을 읽고 맞는 하위 스킬 파일만 골라 읽는다.
---

# Marketing Skills 안내

OpenClaw 시스템 프롬프트를 가볍게 유지하려고, 외부 패키지 [marketingskills](../../external/marketingskills/)의 53개 스킬은 OpenClaw에서 개별 노출을 끄고 이 안내 스킬 하나로 부른다. Codex·Claude의 개별 연결은 그대로다.

## 사용법

1. 아래 표에서 요청에 맞는 스킬을 1~3개 고른다. 비슷한 스킬이 있으면 설명에 적힌 이웃 스킬과 비교한다. 그래도 애매하면 두 스킬의 `SKILL.md` 앞부분 `description`을 읽고 정한다.
2. 고른 스킬의 `SKILL.md`를 읽는다. 경로: `~/workspace/prompt-archive/skills/external/marketingskills/skills/<스킬명>/SKILL.md`
3. 그 스킬이 가리키는 `references/` 등 지원 파일은 필요한 것만 읽는다.
4. 스킬 절차가 필요 없는 단순 질문은 하위 스킬을 읽지 않고 답한다.

## 스킬 목록

| 스킬 | 언제 쓰나 |
| --- | --- |
| `ab-testing` | A/B 테스트 설계·표본·유의성·중단 판단. 페이지 개선안 자체는 `cro` |
| `ad-creative` | 광고 문구·훅·소재 변형 작성과 평가. 예산·채널 전략은 `ads` |
| `ads` | Google·Meta·LinkedIn 유료 광고의 계획·예산·성과 판단. 광고 문구는 `ad-creative` |
| `ai-seo` | ChatGPT·Perplexity·AI Overviews 답변에 인용되기. 일반 검색은 `seo-audit` |
| `analytics` | 측정 계획, GA4·GTM 이벤트, UTM, 지표 계산 점검. 광고 매체로 보내는 전환은 `conversion-tracking` |
| `aso` | App Store·Google Play 등록 정보의 제목·키워드·스크린샷 |
| `attribution` | 어느 채널이 매출을 만들었는지 판단, 증분 실험. 이벤트 설치는 `analytics` |
| `churn-prevention` | 해지 이유, 해지 화면, 유지 제안, 결제 실패 복구. 복귀 메일은 `emails` |
| `co-marketing` | 제휴사 선정과 공동 캠페인·역할 분담. 추천 보상은 `referrals` |
| `cold-email` | 모르는 B2B 고객에게 보내는 첫 영업 메일·후속·발송 도메인. 명단은 `prospecting`, 구독자 메일은 `emails` |
| `community-marketing` | Discord·Slack·포럼 커뮤니티의 개설·참여·운영 |
| `competitor-profiling` | 경쟁사의 가격·기능·포지션 조사. 공개 비교 페이지는 `competitors` |
| `competitors` | "X vs Y"·"X 대안" 같은 공개 비교 페이지 작성. 조사는 `competitor-profiling` |
| `content-strategy` | 어떤 주제를 어떤 순서로 쓸지, 주제 묶음·편집 일정. 글 작성은 `copywriting` |
| `conversion-tracking` | 광고 픽셀·CAPI·전환 누락·중복 점검. 전체 측정 계획은 `analytics` |
| `copy-editing` | 이미 있는 문구의 교정·축약. 새로 쓰기는 `copywriting` |
| `copywriting` | 홈·랜딩·가격·기능 페이지 문구 새로 쓰기. 부분 교정은 `copy-editing` |
| `cro` | 페이지·문의 폼의 전환율 진단과 개선. 가입 과정은 `signup`, 팝업은 `popups` |
| `customer-research` | 인터뷰·설문·리뷰 조사와 해석, 고객 언어 수집 |
| `directory-submissions` | Product Hunt·G2·MCP 등 디렉터리 등록. 그 밖의 링크 확보는 `link-building` |
| `emails` | 구독자·가입자 자동 메일(환영·육성·복귀). 모르는 상대에게 보내는 메일은 `cold-email` |
| `events` | 웨비나·콘퍼런스·부스·밋업의 기획, 참석률, 후속 |
| `free-tools` | 계산기·진단기·생성기 등 써 보는 무료 도구. 내려받는 자료는 `lead-magnets` |
| `image` | 마케팅 이미지·배너·OG 이미지 제작. 광고 소재는 `ad-creative` |
| `influencer-marketing` | 크리에이터 선정·비용·계약·협찬 성과. 제휴 수수료는 `referrals` |
| `launch` | 제품·기능 출시 계획, 베타·대기자 명단, 출시 점검 |
| `lead-magnets` | 이메일을 받고 주는 체크리스트·템플릿·전자책. 써 보는 도구는 `free-tools` |
| `link-building` | 백링크·언급 확보와 링크 방법의 안전성. 언론 보도는 `public-relations` |
| `marketing-council` | 유명 마케터 여러 명의 관점으로 한 결정을 비교 |
| `marketing-ideas` | 무엇을 해 볼지 모를 때 쓰는 성장 아이디어. 전체 계획은 `marketing-plan` |
| `marketing-loops` | 주기적으로 돌릴 AI 마케팅 점검의 동작·기억·중단 조건 |
| `marketing-plan` | 채널·예산·인력·목표를 묶은 전체 마케팅 계획. 포지셔닝이 먼저면 `product-marketing` |
| `marketing-psychology` | 편향·앵커링·사회적 증거 등 구매 심리와 설득의 정직성 |
| `offers` | 서비스·강의·고가 B2B의 제안 구성·보너스·보증. 가격 자체는 `pricing` |
| `onboarding` | 가입한 뒤 첫 사용과 활성화. 가입 과정은 `signup`, 메일은 `emails` |
| `paywalls` | 앱 안의 유료 전환·한도·체험 종료 화면. 가격 결정은 `pricing` |
| `popups` | 팝업·모달·고정 배너의 문구와 노출 시점 |
| `pricing` | 가격·요금제·과금 기준·인상. 앱 안의 결제 화면은 `paywalls` |
| `product-marketing` | 제품·고객·포지셔닝을 정리한 공통 맥락 문서. 새 프로젝트에서 먼저 사용 |
| `programmatic-seo` | 템플릿과 데이터로 검색용 페이지 대량 제작. 기존 사이트 진단은 `seo-audit` |
| `prospecting` | 영업 대상 발굴·구매 신호·연락처 검증. 메일 작성은 `cold-email` |
| `public-relations` | 언론 보도·보도자료·기자 응대·위기 대응 |
| `referrals` | 추천 보상·제휴 수수료·입소문 장치. 크리에이터 계약은 `influencer-marketing` |
| `reverse-engineer-marketing` | 다른 회사가 성장한 과정을 시간순으로 추적해 따라 할 것 찾기. 현재 모습은 `competitor-profiling` |
| `revops` | 리드 단계·점수·배정·영업 인계·CRM 자동화 |
| `sales-enablement` | 제안서·소개 자료·반론 대응·데모 대본·내부 경쟁 비교표 |
| `schema` | JSON-LD 구조화 데이터 추가·오류 수정 |
| `seo-audit` | 검색 순위·색인·기술 SEO 진단. SEO 문제의 원인을 모를 때 먼저 사용 |
| `signup` | 회원가입·체험 시작 과정. 가입한 뒤는 `onboarding` |
| `site-architecture` | 사이트 구조·메뉴·URL·내부 링크·이전 |
| `sms` | 문자·WhatsApp 마케팅과 수신 동의 규정 |
| `social` | SNS 게시물·스레드·캐러셀·짧은 영상 대본·게시 일정. 유료 소재는 `ad-creative` |
| `video` | AI·코드로 마케팅 영상을 만드는 방법 선택과 제작. 무엇을 올릴지는 `social` |

목록은 `external/marketingskills/skills/` 폴더와 같다. 패키지를 갱신해 스킬이 추가·삭제되면 이 표와 `~/.openclaw/openclaw.json`의 `skills.entries` 비활성 목록을 함께 갱신한다.
