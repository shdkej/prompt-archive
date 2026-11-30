# 코드 설계·구현·검증 가이드

코드 구조, 구현 순서, 테스트와 리팩토링 기준을 함께 관리합니다. 사용자 요청과 대상 저장소의 README·기존 구조를 먼저 확인하고, 아래 기본값을 적용합니다. 공통 승인·Git 반영은 [LLM.md](LLM.md#5-운영-기록과-완료-판정), Space의 소스·배포 경계는 [Space README](https://github.com/shdkej/space/blob/main/README.md)를 따릅니다.

**목차**

- [최초 세팅 시 가이드](#최초-세팅-시-가이드)
- [📋 아키텍처 원칙](#-아키텍처-원칙)
- [🎯 설계 요청 가이드](#-설계-요청-가이드)
- [📝 설계 요청 템플릿](#-설계-요청-템플릿)
- [추가 설계 체크 포인트:](#추가-설계-체크-포인트)
- [⚠️ 주의사항](#️-주의사항)
- [구현·테스트·리팩토링](#구현테스트리팩토링)

## 최초 세팅 시 가이드

만약 프로젝트 최초 생성 시 요구사항이라면 각 레이어를 폴더 구조가 아니라 레이어별 단일 파일로 생성해주세요.

- 기본 스택
  - typescript 기반 nextjs
  - 서버리스 우선
    - 서버 필요할 경우 AWS ECS
  - upstash redis
- UI : shadcn/ui
- SEO, GEO(Generative Engine Optimization) 적용 고려
  - SSG 사용
- 인증
  - OAuth google로 세팅. httponly 쿠키 설정
  - 로컬에서는 /api/mock을 통해 인증 통과하도록 설정
  - upstash redis 를 이용해 백엔드 세션 관리
- FailOver, Recovery 되도록
- 비동기 가능한 부분은 비동기 처리
- 모니터링 계측 추가
  - 로그 처리
  - prometheus metric 처리
- 필수 기능에 대한 간단한 테스트 작성
- 피처플래그를 통한 관리
- 코드로 모든게 구성되어야 하고 명령어를 치면 복구
- 인프라 관련
  - CI/CD github workflows로 설정
  - dockerize
    - 작은 컨테이너 이미지, 빠른 스타트
  - stateless 우선
  - 큐 활용 가능

## 📋 아키텍처 원칙

각 이름은 참고용이고 프론트엔드는 그에 맞게 만들어서 진행한다.

### 1. Controller (Lambda Handler)

- **목적**: API 엔드포인트 역할, 비즈니스 플로우를 책처럼 읽히도록 구성
- **규칙**:
  - 1단계 if문만 허용 (간단한 조건문만)
  - 함수명만으로 전체 비즈니스 흐름이 이해되도록 작성
  - 각 줄이 하나의 완성된 비즈니스 액션을 나타냄
  - 구현 세부사항은 완전히 숨김

```
// ✅ 올바른 예시
exports.createUserHandler = async (event) => {
    const request = JSON.parse(event.body);

    await validateUserRequest(request);
    await checkEmailAvailability(request.email);
    await verifyUserPermissions(request);
    const userData = await createNewUser(request);
    await sendWelcomeEmail(userData);

    return buildSuccessResponse(userData);
};
```

### 2. Facade (선택적 - 복잡한 에러 처리 필요시에만)

- **목적**: Controller와 Service 사이의 에러 처리 및 복합 로직 관리
- **규칙**:
  - 단순한 CRUD는 생략 가능 (유연성 확보)
  - 복잡한 비즈니스 로직이나 다양한 에러 처리가 필요할 때만 사용
  - 모든 예외를 적절한 비즈니스 예외로 변환

```
// ✅ 복잡한 경우에만 사용
const UserFacade = {
    async validateUserRequest(request) {
        try {
            await UserService.validateRequest(request);
        } catch (error) {
            throw new ValidationError('사용자 요청 검증 실패', error);
        }
    }
};
```

### 3. Service

- **목적**: 비즈니스 로직들을 조합하여 하나의 완성된 기능 구현
- **규칙**:
  - 간단한 유닛 함수들을 묶어서 비즈니스 로직 구성
  - Domain의 순수 함수들을 조합하여 사용
  - 외부 시스템과의 연동 관리

```
// ✅ 유닛 함수들의 조합
const UserService = {
    async createUser(request) {
        UserDomain.validateEmailFormat(request.email);
        const hashedPassword = UserDomain.hashPassword(request.password);
        const userData = UserDomain.buildUserData({...request, password: hashedPassword});
        return await UserRepository.save(userData);
    }
};
```

### 4. Domain

- **목적**: 순수한 비즈니스 로직을 담은 유닛 함수들
- **규칙**:
  - 외부 의존성 없는 순수 함수들만 포함
  - 각 함수는 하나의 명확한 비즈니스 규칙만 담당
  - 테스트하기 쉬운 작은 단위로 구성

```
// ✅ 순수 함수들
const UserDomain = {
    validateEmailFormat(email) {
        const emailRegex = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
        if (!emailRegex.test(email)) {
            throw new Error('INVALID_EMAIL_FORMAT');
        }
    },

    hashPassword(password) {
        return `hashed_${password}`;
    }
};
```

### 5. Entity/Model

- **목적**: 데이터 구조와 기본 검증을 담당하는 래퍼 클래스
- **규칙**:
  - 리턴값과 데이터를 감싸주는 래퍼 역할
  - 기본적인 데이터 검증 포함
  - 데이터 변환 및 직렬화 담당

## 🎯 설계 요청 가이드

### 요청할 때 포함해야 할 정보:

1. **비즈니스 요구사항**: 구체적인 기능 설명
2. **API 스펙**: 엔드포인트, 요청/응답 형식
3. **복잡도**: 단순한 CRUD인지, 복잡한 비즈니스 로직인지
4. **플랫폼**: Node.js Lambda, Express, 기타

### 설계 시 고려사항:

- **가독성 우선**: Controller에서 비즈니스 플로우가 한눈에 보이도록
- **함수명의 명확성**: 각 함수명이 정확한 비즈니스 의미를 담도록
- **책임 분리**: 각 계층이 명확한 단일 책임을 가지도록
- **유연성**: 복잡도에 따라 Facade 포함/제외 결정
- **에러 처리**: 일관된 에러 처리 전략

## 📝 설계 요청 템플릿

[비즈니스 요구사항]

- 기능: 사용자 주문 생성
- 복잡도: 재고 확인, 결제 처리, 알림 발송 등 다단계 처리
- 플랫폼: Node.js Lambda

[API 스펙]

- POST /orders
- Request: { userId, items, paymentInfo }
- Response: { orderId, status, estimatedDelivery }

[특별 요구사항]

- 재고 부족 시 대안 상품 제안
- 결제 실패 시 자동 재시도
- 실시간 알림 발송

위 아키텍처 패턴으로 설계해주세요.

## 추가 설계 체크 포인트:

아래 내용에 대한 필요 여부를 묻고 필요하다면 생성해주세요

- docs 처리 (openapi)
- 고도화 된 test 처리
- MCP, API Endpoint 처리
- 플러그인 제공 가능한 방식

## ⚠️ 주의사항

1. **함수명과 실제 동작 일치**: 함수명이 단순해 보여도 내부 동작이 복잡하면 안됨
2. **숨겨진 상태 변화 금지**: 함수 간 데이터 전달은 명시적으로
3. **에러 추적 가능**: 각 단계별로 명확한 에러 처리
4. **과도한 추상화 지양**: 불필요한 래핑 함수 생성 금지

## 구현·테스트·리팩토링

Kent Beck의 TDD와 Tidy First를 코드 동작 추가·수정에 적용합니다. 문서 정리처럼 실행 동작이 바뀌지 않는 작업은 변경 유형에 맞는 검증을 사용합니다.

### Red → Green → Refactor

1. 작은 기능 증분 하나를 정하고, 기대 동작을 설명하는 이름의 실패 테스트를 작성합니다. 실패 원인과 메시지가 의도한 동작을 가리키는지 확인합니다.
2. 그 테스트가 통과하는 데 필요한 최소 코드만 구현하고 실행해 Green을 확인합니다.
3. 테스트가 통과한 상태에서 중복·이름·구조를 개선합니다. 확립된 리팩토링 방법을 사용하고 한 번에 한 가지씩 바꾼 뒤 테스트를 다시 실행합니다.
4. 다음 테스트 하나로 반복해 요청한 기능과 검증을 완료합니다. 매 사이클에는 장시간 테스트를 제외한 테스트 모음을 실행하고, 긴 테스트는 대상 저장소의 완료 기준에 따라 실행합니다.

### 구조 변경과 동작 변경의 분리

- 이름 변경·함수 추출·코드 이동처럼 동작을 유지하는 구조 변경과, 기능을 추가·수정하는 동작 변경을 분리합니다. 둘 다 필요하면 구조 정리를 먼저 합니다.
- 구조 변경 전후에 테스트를 실행해 동작 보존을 확인합니다. 구조 변경과 동작 변경은 같은 커밋에 섞지 않습니다.
- 중복 제거, 의도가 드러나는 이름, 명시적 의존성, 작은 단일 책임 함수, 최소 상태·부작용을 기준으로 가장 단순한 해결책을 유지합니다.

### 검증과 커밋

- 대상 저장소의 필수 테스트·빌드·린트를 통과하고 컴파일러·린터 경고를 해결한 뒤 커밋합니다. 실행하지 못한 검증이나 기존 실패는 원인·영향을 구분해 기록하며 통과로 보고하지 않습니다.
- 커밋은 작고 하나의 논리적 작업 단위로 구성하고, 메시지에 구조 변경인지 동작 변경인지 드러냅니다. 브랜치·원격 반영·완료 판정은 `LLM.md` §5를 따릅니다.

### 단계별 실습 모드

사용자가 `plan.md`와 “go”를 이용한 단계별 TDD 진행을 명시한 경우에만 그 계약을 적용합니다. “go”마다 `plan.md`의 다음 미완료 테스트 하나를 골라 테스트와 통과에 필요한 최소 코드를 구현합니다. 일반 개발 요청에는 이 대기 방식을 적용하지 않고, 허용된 범위의 구현·검증을 이어갑니다.
