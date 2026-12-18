# 12. 앱 API 설계

> v0.1 초안 · 2026-12-17 · 검토 대기
> 관련 문서: [00 아키텍처](00-architecture.md), [07 판정 엔진](07-eligibility-engine.md) 11장, [08 RAG](08-rag-qa.md), [10 에이전트](10-agent.md), [11 DB](11-database.md), 기획 [03 요구사항](../chaenggim-planning/03-requirements.md), [05 화면](../chaenggim-planning/05-screens.md)

## 1. 범위

React Native(Expo) 앱과 정책 공유용 웹 페이지가 부르는 API다. 운영 도구(09)는 같은 서버의 별도 경로(`/ops`)로, 이 문서의 인증과 섞지 않는다.

정해진 큰 방향 (상훈 결정, 2026-12-17):

| 항목 | 결정 |
| --- | --- |
| API 방식 | REST + OpenAPI (FastAPI가 OpenAPI 문서를 자동으로 만든다) |
| 스트리밍 | SSE (Server-Sent Events). 에이전트·질문하기 답변에만 쓴다 |
| 로그인 유지 | 짧은 액세스 JWT + 리프레시 토큰 교체(rotation) |
| 앱의 API 호출 코드 | OpenAPI에서 자동 생성 |

## 2. 공통 규칙

| 규칙 | 내용 |
| --- | --- |
| 주소 | `https://api.<도메인>/v1/...`. 공유 웹 페이지는 `https://<도메인>/p/{policy_id}` |
| 형식 | 요청·응답 JSON, 필드는 `snake_case`, 시각은 ISO 8601 UTC(`2026-12-17T05:00:00Z`), 날짜만 있는 값(마감일)은 `YYYY-MM-DD` KST 기준 |
| ID | UUIDv7 문자열 (11 5장) |
| 목록 | 커서 방식. `?limit=20&cursor=...` → 응답 `{ items: [...], next_cursor }`. UUIDv7이 시간순이라 커서를 만들기 쉽다 |
| 앱 버전 | 모든 요청에 `X-App-Version: 1.3.0`, `X-Platform: ios/android`. 지원 안 하는 버전이면 `426` + `app_update_required` |
| 개인정보 | 주소(URL)와 쿼리 문자열에 개인정보를 넣지 않는다. 질문 내용·프로필 값은 본문(body)으로만 보낸다. 서버 접근 기록에는 본문을 남기지 않는다 |
| 멱등 | 별도 멱등 키 테이블을 두지 않고, 자연스러운 키로 중복을 막는다: 보드 담기는 `(user_id, policy_id)` 유일, 확인 행동은 `pending_action.status`로 한 번만 실행, 오류 신고는 같은 판정 스냅샷 해시로 한 번만 (판단 7) |
| 호환 | `/v1` 안에서는 필드 추가만 한다. 필드 삭제·의미 변경은 새 필드를 만들고 옛 필드는 최소 지원 앱 버전이 올라간 뒤 지운다. 앱 스토어에 옛 버전이 오래 남기 때문이다 |

## 3. 인증

### 3-1. 토큰

| 토큰 | 형식 | 수명 | 앱 저장 위치 |
| --- | --- | --- | --- |
| 액세스 토큰 | JWT (ES256 서명). `sub`=user_id, `kind`=`member`/`guest`, `exp`, `kid` | 15분 | 메모리 |
| 리프레시 토큰 | 무작위 256비트 문자열 (JWT 아님). 서버에는 SHA-256 해시만 저장 | 90일, 쓸 때마다 새로 발급(교체)하며 90일을 다시 센다 (상훈 결정) | `expo-secure-store` (iOS 키체인, Android 키스토어) |

- **서명 키:** AWS Secrets Manager에 두고, `kid`로 키 두 개를 함께 받아 주며 교체한다.
- **교체와 재사용 감지:** 리프레시 토큰을 쓰면 그 토큰은 `used` 처리하고 새 토큰을 준다. 이미 쓴 토큰이 다시 오면 탈취로 보고 그 토큰 가족(`family_id`) 전체를 끊는다. 사용자는 다시 로그인한다.
- **동시 갱신:** 앱이 여러 요청에서 동시에 갱신하면 재사용으로 오인된다. 그래서 (1) 앱은 갱신을 한 곳에서 한 번만 하고(갱신 중이면 다른 요청은 기다림), (2) 서버는 방금(10초 안) 교체된 토큰이 다시 오면 같은 새 토큰을 돌려준다.
- **로그아웃·탈퇴:** 리프레시 토큰 가족을 끊는다. 이미 나간 액세스 토큰은 최대 15분 살아 있지만, 탈퇴(F-20)는 `app_user`가 지워져 다음 요청에서 `401`이 난다.

### 3-2. 로그인 흐름 (F-19)

```mermaid
sequenceDiagram
    participant A as 앱
    participant P as 카카오/애플/구글
    participant S as 챙김 API
    A->>P: 각 회사 SDK로 로그인
    P-->>A: ID 토큰 (OIDC)
    A->>S: POST /v1/auth/{provider} { id_token, nonce, guest_token? }
    S->>P: 공개키로 ID 토큰 서명·aud·nonce 검증
    S-->>A: access_token, refresh_token, user, is_new
```

- **로그인 수단 (상훈 결정, 2026-12-17):** 기본은 카카오·구글 두 개. 애플 로그인은 **iOS 앱에서만** 함께 보여 준다. 앱스토어 심사 지침 4.8은 구글·카카오 같은 외부 로그인을 쓰는 앱에 개인정보를 덜 모으는 동등한 로그인 수단(이름·이메일만, 이메일 숨기기 가능, 광고 추적 없음)을 함께 두라고 요구하고, 그 표준 답이 애플 로그인이기 때문이다. 상훈은 빼고 싶었지만 심사에 걸리면 유지하기로 했다. Android와 웹에는 애플 버튼을 두지 않는다.
- 세 곳 모두 OIDC ID 토큰을 준다. 서버는 ID 토큰만 검증하고 각 회사의 액세스 토큰은 받지 않는다(필요한 권한이 없음). 구현 전에 카카오 OIDC 설정과 애플 로그인 정책을 최신 문서로 확인한다.
- `guest_token`이 오면 그 비회원이 기기에서 만든 체험 판정(07 판단 6)을 가입 후 프로필로 옮길 수 있게 `is_new`와 함께 안내한다. 프로필 값 자체는 기기에서 `PUT /v1/me/profile`로 올린다(서버에 비회원 값이 없으므로).

### 3-3. 비회원

- `POST /v1/auth/guest { device_id }` → `kind=guest` 액세스 토큰(15분) + 리프레시 토큰(90일). DB에는 `guest_id`와 기기 ID 해시만 저장하고 프로필은 저장하지 않는다.
- 비회원이 부를 수 있는 것: 검색·상세, 체험 판정(`POST /v1/eligibility/preview`), 질문하기 하루 3개.
- 앱을 지웠다 깔면 새 비회원이 된다. 하루 3개 제한을 우회할 수는 있지만, 같은 IP의 비회원 질문을 하루 30개로 묶어 대량 우회는 막는다(5장).

## 4. 엔드포인트

`인증` 열: 공개 = 토큰 없어도 됨, 비회원 = guest 이상, 회원 = member만.

### 4-1. 계정·프로필

| 요청 | 인증 | 하는 일 | 요구사항 |
| --- | --- | --- | --- |
| `POST /v1/auth/{provider}` | 공개 | 소셜 로그인·가입 | F-19 |
| `POST /v1/auth/guest` | 공개 | 비회원 토큰 | F-19 |
| `POST /v1/auth/refresh` | 공개 | 토큰 교체 | |
| `POST /v1/auth/logout` | 회원 | 이 기기의 토큰 가족 끊기 | |
| `GET /v1/me` | 회원 | 계정, 동의 상태, 오늘 남은 질문 수 | |
| `GET /v1/me/profile` | 회원 | 프로필 값 + 출처·시점. 민감 값은 표시용 문구로 (예: "중위소득 100~120%") | F-02 |
| `PUT /v1/me/profile` | 회원 | 여러 필드를 한 번에 저장 (온보딩, 가입 직후 기기 값 옮기기) | F-01 |
| `PATCH /v1/me/profile/{field}` | 회원 | 한 필드 수정. 저장 후 재판정 이벤트 | F-02 |
| `POST /v1/me/consents` | 회원 | 동의 기록 (피드백 대화 1년 보관 등) | 기획 06 |
| `DELETE /v1/me` | 회원 | 탈퇴. 즉시 삭제 (11 8장) | F-20 |
| `DELETE /v1/me/data/{kind}` | 회원 | 프로필·보드·대화 기록만 골라 지우기 | F-20 |

### 4-2. 정책 찾기·상세

| 요청 | 인증 | 하는 일 | 요구사항 |
| --- | --- | --- | --- |
| `GET /v1/policies?q=&category=&region=&status=open&sort=deadline` | 공개 | 검색·필터. 키워드는 pg_bigm, 일상어는 별칭 + 벡터 (08 4장) | F-04 |
| `GET /v1/policies/{id}` | 공개 | 지원 내용, 대상 요약, 기간, 서류, 공고 원문 링크, 공고 상태 | F-05 |
| `GET /v1/policies/{id}/notice` | 공개 | 최신 공고 버전의 조항 목록 (인용 링크 이동용) | F-05 |
| `GET /v1/public/policies/{id}` | 공개 | 공유 웹 페이지용 요약. CDN 캐시 10분 | F-05 |

### 4-3. 판정·추천 (07)

| 요청 | 인증 | 하는 일 | 요구사항 |
| --- | --- | --- | --- |
| `GET /v1/policies/{id}/eligibility` | 회원 | 판정 결과 + 근거 인용 + 다음 질문 (07 5장) | F-06 |
| `POST /v1/policies/{id}/eligibility/answers` | 회원 | 확인 필요 답 저장(`self_confirmed`) 후 다시 계산한 결과 | F-06 |
| `POST /v1/eligibility/preview` | 비회원 | 본문의 프로필로 계산만 하고 저장 안 함 (07 판단 6). 정책 1개만, 다른 정책이면 `403 member_only`로 가입 유도 | F-19 |
| `GET /v1/recommendations` | 회원 | 신청 대상 → 확인 필요 순, 같은 판정은 마감 순 | F-07 |
| `POST /v1/policies/{id}/eligibility/report` | 회원 | 판정 오류 신고. 당시 스냅샷 저장 (07 판단 7) | F-21 |
| `GET /v1/me/reports` | 회원 | 내 신고와 처리 결과 | F-21 |

### 4-4. 보드·신청 준비

| 요청 | 인증 | 하는 일 | 요구사항 |
| --- | --- | --- | --- |
| `GET /v1/board` | 회원 | 단계별 정책 (관심, 신청 준비, 심사 중, 수혜 중) + 마감 D-day | F-10 |
| `PUT /v1/board/{policy_id}` | 회원 | 담기 또는 단계 옮기기 `{ stage }`. 같은 요청을 두 번 보내도 결과 같음 | F-10 |
| `DELETE /v1/board/{policy_id}` | 회원 | 보드에서 빼기 (앱의 "되돌리기"도 이것) | F-10 |
| `PATCH /v1/board/{policy_id}/result` | 회원 | 선정·탈락, 받은 금액 기록 | F-11 (P1) |
| `POST /v1/board/{policy_id}/prep` | 회원 | 신청 준비 시작: 서류 체크리스트 생성 | F-12 |
| `PATCH /v1/board/{policy_id}/checklist/{item_id}` | 회원 | 서류 준비 완료 체크 | F-12 |
| `GET /v1/policies/{id}/apply-link` | 공개 | 공식 신청 페이지 링크 (제출은 하지 않음) | F-13 |

### 4-5. 대화 (에이전트·질문하기, 08·10)

| 요청 | 인증 | 하는 일 | 요구사항 |
| --- | --- | --- | --- |
| `POST /v1/agent/sessions` | 비회원 | 대화 시작 `{ channel: chat/policy_qa, policy_id? }`. 비회원은 `policy_qa`만 | F-09 |
| `POST /v1/agent/sessions/{id}/turns` | 비회원 | 메시지 보내기. **응답이 SSE 스트림** (6장) | F-09 |
| `GET /v1/agent/turns/{turn_id}/events?after={seq}` | 비회원 | 끊긴 스트림 이어 받기 (SSE) | |
| `GET /v1/agent/sessions/{id}` | 비회원 | 지난 대화 불러오기 (턴별 완성된 응답) | |
| `POST /v1/agent/actions/{action_id}/confirm` | 회원 | 확인 카드의 "네" 버튼. 앱 API가 행동을 실행하고 LangGraph를 재개 (10 2장). 응답도 SSE | F-09 |
| `POST /v1/agent/actions/{action_id}/reject` | 회원 | 확인 카드의 "아니요" | |
| `POST /v1/agent/turns/{turn_id}/feedback` | 비회원 | 도움 됐어요·아쉬워요 + 이유. 아쉬워요는 운영 작업함으로 | F-21 |

`ask_user` 도구가 띄운 질문 카드에 답하는 것은 새 턴이다. 본문에 `{ answer_to: card_id, value }`를 담아 보내면 LLM이 문장으로 다시 해석할 필요 없이 값이 그대로 들어간다.

### 4-6. 알림 (F-15, F-16)

| 요청 | 인증 | 하는 일 |
| --- | --- | --- |
| `PUT /v1/devices/{device_id}` | 회원 | Expo 푸시 토큰, 플랫폼, 앱 버전 등록·갱신 |
| `DELETE /v1/devices/{device_id}` | 회원 | 로그아웃 시 푸시 해제 |
| `GET /v1/notifications` | 회원 | 알림함 (S-10) |
| `POST /v1/notifications/read` | 회원 | 읽음 처리 `{ ids }` |
| `GET /v1/me/notification-prefs`, `PUT ...` | 회원 | 마감·새 정책 알림 켜고 끄기, 조용한 시간 |

## 5. 오류 형식과 제한

### 5-1. 오류 형식

RFC 9457 Problem Details(`application/problem+json`)에 앱이 분기할 `code`와 사용자에게 보여 줄 한국어 문구를 더한다.

```json
{
  "type": "https://api.<도메인>/errors/quota_exceeded",
  "title": "Daily question limit reached",
  "status": 429,
  "code": "quota_exceeded",
  "message": "오늘 질문은 다 쓰셨어요. 내일 다시 물어봐 주세요.",
  "retry_after": "2026-12-18T00:00:00+09:00",
  "request_id": "0193f2..."
}
```

| `code` | HTTP | 앱이 할 일 |
| --- | --- | --- |
| `validation_failed` | 422 | 필드별 `errors` 배열을 입력칸 옆에 표시 |
| `unauthenticated` / `token_expired` | 401 | 리프레시 후 한 번 재시도, 실패면 로그인 화면 |
| `refresh_reused` | 401 | 로그인 화면 ("다른 기기에서 로그인이 감지됐어요") |
| `member_only` | 403 | 가입 유도 시트 |
| `not_found` | 404 | |
| `policy_not_reviewed` | 409 | 검수 전 정책. 판정 대신 "준비 중" 카드 |
| `action_expired` / `action_already_done` | 409 | 확인 카드를 비활성화 |
| `quota_exceeded` | 429 | 오늘 질문 소진. `retry_after`까지 입력창 잠금 |
| `rate_limited` | 429 | `Retry-After` 헤더만큼 기다림 |
| `llm_budget_paused` | 200 (스트림 안 `mode`) | 오류가 아니라 검색만 모드로 응답 (08 7장) |
| `app_update_required` | 426 | 스토어 이동 |
| `internal` | 500 | "잠시 후 다시" + `request_id` 신고 버튼 |

`request_id`는 모든 응답 헤더(`X-Request-Id`)와 로그에 남겨 오류 신고와 서버 기록을 잇는다.

### 5-2. 사용량 제한

| 대상 | 제한 | 어디서 |
| --- | --- | --- |
| 질문(에이전트 턴, 질문하기) 회원 | 하루 20개 (KST 자정 기준) | DB `platform.llm_usage` 집계 (08 7장) |
| 질문 비회원 | 비회원 토큰당 하루 3개, 같은 IP의 비회원 합계 하루 30개 | DB |
| LLM 월 예산 | 답변 $80 넘으면 검색만 모드 | DB (00 5-1) |
| 일반 요청 | IP당 5분에 1,000회 | AWS WAF 속도 규칙 (ALB 앞) |
| 로그인·토큰 | IP당 5분에 100회 | AWS WAF 속도 규칙 |
| 체험 판정 | 비회원 토큰당 **정책 1개** (상훈 결정). 그 정책 안에서 확인 필요에 답하며 다시 계산하는 것은 하루 50회까지 | DB (`app.guest.preview_policy_id`) |

질문 제한은 턴이 **시작될 때** 하나를 차감하고, 서버 오류로 답이 안 나간 턴은 돌려준다. 남은 개수는 `GET /v1/me`와 스트림의 `turn.completed` 이벤트로 알려 준다.

## 6. SSE 스트림 (에이전트·질문하기)

### 6-1. 연결

- `POST /v1/agent/sessions/{id}/turns` 요청의 응답이 곧바로 `text/event-stream`이다. 브라우저 `EventSource`는 GET만 되지만 앱에서는 쓰지 않으므로 문제없다.
- 서버: FastAPI 0.135.0부터 들어온 내장 SSE(`fastapi.sse.EventSourceResponse`, `ServerSentEvent`)를 쓴다. POST도 지원하고, 15초마다 `ping` 주석을 보내 프록시가 연결을 끊지 않게 하며, `X-Accel-Buffering: no`를 붙인다 ([FastAPI 문서](https://fastapi.tiangolo.com/tutorial/server-sent-events/)).
- 앱: Expo SDK 52부터 있는 `expo/fetch`의 스트리밍 응답(`response.body.getReader()`)으로 읽고, SSE 줄 해석은 30줄 정도의 작은 함수로 직접 쓴다. 구현 전에 우리 Expo 버전에서 Android·iOS 둘 다 실제로 조각조각 오는지 먼저 시험한다. 안 되면 XHR 기반 SSE 라이브러리로 바꾼다.
- ALB 유휴 시간 제한(기본 60초)보다 `ping` 간격이 짧아 연결이 유지된다.

### 6-2. 이벤트

모든 이벤트는 `id`(턴 안에서 1부터 오르는 번호)와 `event`(종류), `data`(JSON)를 가진다.

| `event` | `data` | 앱이 할 일 |
| --- | --- | --- |
| `turn.started` | `{ turn_id, session_id }` | |
| `status` | `{ text: "자격을 확인하고 있어요" }` | 말풍선 위 진행 문구 |
| `card` | `{ card_id, kind: policy/eligibility/checklist/question/confirm/result, payload }` | 카드 그리기. `payload`는 각 API 응답과 같은 스키마 |
| `sentence` | `{ index, text, citations: [{ segment_id, quote, notice_title, notice_date, url }] }` | 문장 추가. 인용 검사를 통과한 문장만 온다 (08 5장) |
| `action.proposed` | `{ action_id, kind, summary, expires_at }` | 확인 카드에 "네/아니요" 버튼 |
| `turn.completed` | `{ mode: agent/search_only/no_evidence/crisis, questions_left, truncated }` | 입력창 다시 열기 |
| `error` | `{ code, message }` | 이미 받은 문장은 두고 오류 줄 표시 |

예:

```text
event: turn.started
id: 1
data: {"turn_id":"0193f2...","session_id":"0193f1..."}

event: status
id: 2
data: {"text":"청년 월세 지원 자격을 확인하고 있어요"}

event: card
id: 3
data: {"card_id":"c1","kind":"eligibility","payload":{...}}

event: sentence
id: 4
data: {"index":0,"text":"거의 다 맞는데 한 가지만 확인하면 돼요.","citations":[]}

event: turn.completed
id: 6
data: {"mode":"agent","questions_left":17,"truncated":false}
```

### 6-3. 끊겼을 때

- 서버는 보낸 이벤트를 `app.agent_turn_event`에 같이 저장한다. 연결이 끊겨도 **턴은 서버에서 끝까지 돈다**(상한 안에서).
- 앱은 다시 연결할 때 `GET /v1/agent/turns/{turn_id}/events?after={마지막 id}`(또는 `Last-Event-ID` 헤더)로 놓친 이벤트부터 받는다. 턴이 끝났으면 남은 이벤트를 주고 닫는다.
- 받기 시작한 턴은 질문 수에서 돌려주지 않는다(답은 만들어졌으므로).
- `agent_turn_event`는 턴과 같이 90일 보관한다. 대화를 다시 열 때는 이벤트가 아니라 `agent_turn.response`(완성본)를 쓴다.

## 7. OpenAPI와 앱 코드 자동 생성

```mermaid
flowchart LR
    F[FastAPI 라우터<br/>Pydantic 모델] -->|CI에서 내보내기| O[openapi.json<br/>저장소에 커밋]
    O -->|oasdiff| B{깨지는 변경?}
    B -- 있음 --> X[CI 실패<br/>새 필드로 바꾸기]
    B -- 없음 --> G[openapi-typescript<br/>타입 생성]
    G --> C[openapi-fetch 클라이언트<br/>+ TanStack Query]
```

- **원본은 서버 코드다.** Pydantic 모델이 곧 계약이다. CI에서 `openapi.json`을 내보내 저장소에 커밋하고, 바뀐 부분을 PR에서 사람이 본다.
- **깨지는 변경 검사:** `oasdiff breaking`으로 지난 배포본과 비교해 필드 삭제·타입 변경이 있으면 CI를 멈춘다 (2장 호환 규칙).
- **앱 쪽 생성:** `openapi-typescript`로 타입만 만들고, 호출은 `openapi-fetch`(아주 작은 런타임), 캐시·재시도는 TanStack Query로 한다. 큰 SDK를 통째로 만드는 생성기(openapi-generator)보다 생성 결과가 작고 읽기 쉽다. 도구 버전은 구현 전에 다시 확인한다.
- **SSE는 반만 자동:** OpenAPI는 스트림 안 이벤트를 표현하는 힘이 약하다. 그래서 이벤트 `data` 스키마들을 `AgentEvent`라는 판별 유니온(`event` 값으로 구분) 컴포넌트로 OpenAPI에 등록해 **타입은 자동 생성**하고, 스트림을 읽는 함수(6-1)만 손으로 쓴다.
- **인증 끼우기:** `openapi-fetch`의 미들웨어 하나에서 액세스 토큰을 붙이고, `401 token_expired`면 리프레시 후 한 번 재시도한다(3-1 동시 갱신 규칙).

## 8. 보안 점검표

| 항목 | 내용 |
| --- | --- |
| 전송 | HTTPS만. HSTS. 앱은 인증서 고정(pinning)은 하지 않는다 (인증서 교체 때 앱이 먹통 되는 위험이 더 큼) |
| 권한 | 모든 회원 API는 토큰의 `sub`로만 사용자를 정한다. 경로에 `user_id`를 받지 않는다 (남의 데이터 조회 방지) |
| 에이전트 | 도구에 `user_id`를 LLM 인자로 주지 않는다 (10 6장). 확인 행동은 `confirm` API로만 실행 |
| 민감 값 응답 | 프로필 조회는 표시용 문구. 정확한 건보료 금액은 응답에 넣지 않고 "입력함"만 (07 판단 3) |
| 로그 | 본문, 토큰, 쿼리 문자열의 `q` 값은 기록하지 않음. `request_id`, 경로 템플릿, 상태 코드, 지연 시간만 |
| CORS | 공유 웹 페이지 도메인만 `GET /v1/public/*`에 허용. 나머지는 앱 전용이라 CORS 열지 않음 |
| 운영 도구 | `/ops`는 별도 세션 인증(09 OTP). 앱 토큰으로 접근 불가 |

## 9. 데이터 모델 추가 (11에 반영할 것)

| 테이블 | 스키마 | 내용 | 주요 열 |
| --- | --- | --- | --- |
| `refresh_token` | `app` | 리프레시 토큰 | `id`, `user_id` 또는 `guest_id`, `family_id`, `token_hash`, `device_id`, `issued_at`, `expires_at`, `used_at`, `replaced_by`, `revoked_at` |
| `guest` | `app` | 비회원 | `id`, `device_hash`, `preview_policy_id` (체험한 정책 1개), `created_at`, `last_seen_at`. 90일 미사용 시 삭제 (리프레시 토큰 수명과 같게) |
| `agent_turn_event` | `app` | 끊김 복구용 스트림 이벤트 | `turn_id`, `seq`, `event`, `data` (jsonb), `created_at`. PK `(turn_id, seq)`. 90일 |

`agent_session.user_id`가 비어 있는 비회원 대화는 `guest_id`를 둔다. 비회원 대화는 기획 06 4-3대로 가린 질문·답변만 90일 보관한다.

## 판단 근거 (왜 이렇게 설계했나)

### 판단 1. API 방식은 REST + OpenAPI

**상황.** 앱 하나(React Native)와 공유 웹 페이지가 서버 하나(FastAPI)를 부른다. 개발자는 혼자이고, 화면 수(S-01~S-11)에 비해 데이터 모양은 단순하다.

**검토한 선택지.** (1) REST + OpenAPI, (2) GraphQL, (3) tRPC, (4) gRPC.

**결정.** REST + OpenAPI (상훈 결정).

**이유.** FastAPI는 Pydantic 모델로 OpenAPI 문서를 저절로 만들어 주므로 계약 문서를 따로 쓰지 않아도 된다. GraphQL은 화면마다 필요한 필드가 크게 다르고 클라이언트 팀이 여럿일 때 이득이 큰데, 우리는 클라이언트가 하나다. 대신 N+1 쿼리, 캐시, 권한 검사를 필드 단위로 다시 설계해야 하는 비용이 든다. tRPC는 서버도 TypeScript여야 해서 Python 결정과 맞지 않고, gRPC는 모바일·웹에서 프록시가 더 필요하다. 공유 웹 페이지는 CDN 캐시가 중요한데 REST의 GET은 그대로 캐시된다.

**대가와 보완.** 한 화면에 여러 요청이 필요할 수 있다. 홈(S-02)처럼 무거운 화면은 `GET /v1/recommendations`가 카드에 필요한 요약을 한 번에 주도록 화면 맞춤 응답을 만들어 보완한다.

### 판단 2. 실시간 응답은 SSE, 그리고 POST 응답으로 바로 흘린다

**상황.** 질문 답변은 첫 문장이 늦으면(08의 목표 5초 안) 사용자가 기다리지 못한다. 그래서 문장 단위로 흘려보내야 하고, 에이전트는 중간에 상태 문구와 카드도 보낸다.

**검토한 선택지.** (1) SSE, (2) WebSocket, (3) 완성될 때까지 기다렸다 한 번에, (4) 짧은 주기로 다시 묻기(폴링).

**결정.** SSE (상훈 결정). 메시지를 보내는 POST의 응답 자체를 스트림으로 한다.

**이유.** 흐름이 "질문 하나 → 답 하나"로 한쪽 방향이다. WebSocket은 양방향이 필요할 때 좋지만, 연결 상태 관리·재연결·로드밸런서 설정·인증(헤더를 못 붙임)이 더 복잡하다. SSE는 보통 HTTP라 인증 미들웨어, WAF, 로그, 사용량 제한을 다른 API와 똑같이 쓴다. FastAPI가 0.135.0부터 SSE를 내장해서 별도 라이브러리도 필요 없다. 기다렸다 한 번에 주면 Gemini가 다 쓸 때까지 6~10초를 빈 화면으로 기다려야 하고, 폴링은 요청 수만 늘린다. 별도 스트림 주소를 GET으로 여는 방식 대신 POST 응답으로 바로 흘린 것은, 요청 하나로 끝나 "메시지는 갔는데 스트림 연결은 실패"하는 중간 상태가 없기 때문이다.

**대가와 보완.** 모바일 네트워크에서는 연결이 자주 끊긴다. 그래서 이벤트에 번호를 붙여 DB에 같이 저장하고, 턴은 서버에서 끝까지 돌린 뒤 앱이 놓친 번호부터 이어 받게 했다(6-3). React Native의 기본 fetch는 스트리밍을 못 해서 `expo/fetch`에 기대는데, 환경에 따라 동작이 다르다는 보고가 있어 구현 첫 주에 실기기로 먼저 시험한다.

### 판단 3. 로그인은 짧은 JWT + 리프레시 토큰 교체

**상황.** 앱은 한 번 로그인하면 몇 달씩 로그인 상태로 쓴다. 동시에 소득·건보료 같은 민감 정보를 다루므로 토큰이 새면 피해가 크다.

**검토한 선택지.** (1) 15분 액세스 JWT + 쓸 때마다 바뀌는 리프레시 토큰, (2) 서버 세션 ID 하나를 오래 쓰기, (3) 오래가는 JWT 하나.

**결정.** (1) (상훈 결정).

**이유.** 액세스 토큰은 DB 조회 없이 서명만 확인하면 되어 모든 요청이 가볍다. 15분이 지나면 저절로 죽으니 새도 피해 시간이 짧다. 리프레시 토큰은 매번 바뀌므로, 훔친 토큰을 누군가 쓰면 원래 주인이 다음에 쓸 때 "이미 쓴 토큰"이 감지되고 그 가족 전체를 끊을 수 있다(OAuth 2.0 보안 권고의 교체·재사용 감지 방식). 서버 세션은 단순하고 즉시 끊기가 쉽지만 요청마다 DB를 봐야 하고, 오래가는 JWT는 끊을 방법이 없다. 리프레시 토큰을 JWT가 아닌 무작위 문자열로 하고 해시만 저장한 것은, DB가 새도 토큰을 쓸 수 없게 하기 위해서다.

리프레시 토큰 수명은 90일로 하고 쓸 때마다 연장한다(상훈 결정). 정책 앱은 마감 시기에만 몇 주 간격으로 여는 경우가 많아 30일이면 재로그인이 잦고, 교체·재사용 감지가 있어 오래 두어도 탈취 위험은 늘지 않는다.

**대가와 보완.** 앱이 동시에 여러 번 갱신하면 정상 사용자가 탈취로 오인될 수 있다. 앱은 갱신을 한 곳에서만 하고, 서버는 10초 안의 중복 갱신에 같은 결과를 돌려주는 유예를 둔다. 액세스 토큰은 즉시 끊을 수 없지만 15분이면 사라지고, 탈퇴는 사용자 행이 지워져 바로 막힌다.

### 판단 4. 앱 API 코드는 OpenAPI에서 자동 생성하되, 작은 생성기를 쓴다

**상황.** 서버(Python)와 앱(TypeScript)이 언어가 달라 타입을 공유할 수 없다. 혼자 개발하니 서버 필드 이름을 바꾸고 앱을 안 고쳐 생기는 오류가 가장 흔할 것이다.

**검토한 선택지.** (1) 자동 생성, (2) 손으로 작성. 자동 생성 안에서는 (a) openapi-generator 같은 전체 SDK 생성, (b) 타입만 생성 + 작은 fetch 클라이언트.

**결정.** 자동 생성 (상훈 결정). 도구는 (b) `openapi-typescript` + `openapi-fetch`로 제안한다.

**이유.** 서버가 바뀌면 앱 빌드가 바로 타입 오류를 내서, 실행해 보기 전에 어긋남을 잡는다. (b)는 만들어지는 것이 타입 정의뿐이라 생성물이 작고 읽기 쉬우며, 캐시·재시도는 이미 많이 쓰는 TanStack Query에 맡길 수 있다. 전체 SDK 생성기는 클래스와 설정이 많이 생겨 React Native 번들이 커지고 생성 코드를 고치기 어렵다. 거기에 `oasdiff`로 깨지는 변경을 CI에서 막아, 앱 스토어에 남아 있는 옛 앱 버전도 지킨다.

**대가와 보완.** SSE 스트림 안의 이벤트는 OpenAPI가 잘 표현하지 못한다. 이벤트 스키마를 OpenAPI 컴포넌트로 등록해 타입은 자동으로 받고, 스트림 읽는 함수만 손으로 쓴다.

### 판단 5. 질문 제한은 DB로, 짧은 폭주는 AWS WAF로. Redis는 두지 않는다

**상황.** 하루 질문 수(회원 20, 비회원 3)와 LLM 월 예산은 돈과 바로 이어져 정확해야 한다. 반면 초당 요청 폭주는 대충 막아도 된다.

**결정.** 하루 질문 수와 예산은 이미 있는 `platform.llm_usage`로 DB에서 센다. 짧은 시간의 요청 폭주는 ALB 앞의 AWS WAF 속도 규칙으로 막는다. MVP에서는 Redis를 두지 않는다.

**이유.** 질문은 하루에 많아야 수천 개라 DB로 세도 부담이 없고, 이미 비용 기록에 쓰는 테이블이라 "제한"과 "비용"이 같은 숫자를 본다. 초 단위 제한을 위해 Redis를 두면 운영할 것이 하나 늘고 비용도 든다. WAF는 관리형이라 서버 코드와 무관하게 IP 기준 폭주를 막는다.

**대가와 보완.** WAF 속도 규칙은 IP 단위라 같은 통신사 NAT 뒤 사용자들이 묶일 수 있어 기준을 넉넉히(5분 1,000회) 잡았다. 사용자 단위로 세밀한 제한이 필요해지면 그때 Redis를 넣는다.

### 판단 6. 오류는 표준 형식 + 앱이 분기할 코드 + 보여 줄 문구

**상황.** 앱은 오류에 따라 다른 화면을 띄워야 한다(가입 유도, 질문 소진, 업데이트 필요). HTTP 상태 코드만으로는 구분이 안 된다(같은 429라도 "오늘 소진"과 "너무 빠름"은 다르게 보여 줘야 함).

**결정.** RFC 9457 Problem Details에 `code`(안 바뀌는 영어 식별자)와 `message`(한국어 문구)를 더한다.

**이유.** 표준 형식이라 FastAPI와 생성된 클라이언트가 그대로 다룰 수 있다. 앱은 문구가 아니라 `code`로 분기하니, 문구를 다듬어도 앱이 깨지지 않는다. 문구를 서버가 주면 앱 업데이트 없이 안내를 고칠 수 있다.

**대가와 보완.** 코드 목록이 늘면 관리가 필요하다. 코드는 OpenAPI의 enum으로 등록해 앱에서 빠진 분기를 타입으로 잡는다. LLM 예산 초과는 오류가 아니라 정상 응답의 `mode`로 표현했다. 사용자는 여전히 검색 결과를 받기 때문이다.

### 판단 7. 멱등 키 테이블 대신 자연스러운 키

**상황.** 모바일에서는 응답을 못 받고 같은 요청을 다시 보내는 일이 흔하다. 보드에 두 번 담기거나 확인 행동이 두 번 실행되면 안 된다.

**결정.** 범용 `Idempotency-Key` 테이블을 두지 않는다. 보드는 `PUT`(같은 상태로 덮어쓰기)과 `(user_id, policy_id)` 유일 제약, 확인 행동은 `pending_action.status`가 `pending`일 때만 실행, 신고는 스냅샷 해시로 한 번만 받는다.

**이유.** 쓰기 API가 몇 개 안 되고 모두 "같은 결과로 수렴"하게 만들 수 있다. 범용 멱등 테이블은 저장·만료·동시성 처리가 따로 필요해 지금 규모에 비해 무겁다. 결제처럼 되돌릴 수 없는 쓰기가 생기면 그때 도입한다.

### 판단 8. 비회원도 토큰을 받는다

**상황.** 비회원은 질문하기 하루 3개, 체험 판정을 쓸 수 있다(F-19). 제한을 세려면 누구인지 알아야 하는데 계정은 없다.

**결정.** 기기별 비회원 토큰(`kind=guest`)을 발급한다. 프로필은 저장하지 않는다.

**이유.** IP만으로 세면 같은 와이파이의 여러 명이 3개를 나눠 쓰게 되고, 아무 표시 없이 받으면 셀 방법이 없다. 회원과 같은 토큰 구조를 쓰면 인증 미들웨어와 생성된 클라이언트를 그대로 쓴다. 가입할 때 비회원 토큰을 함께 보내면 체험하던 흐름을 이어 갈 수 있다.

체험 판정은 정책 1개로 묶었다(상훈 결정). 판정은 LLM을 쓰지 않아 비용 문제는 없지만, 기획의 "1회 체험" 뜻대로 한 정책에서 챙김의 판정 카드를 경험하게 하고 다음부터는 가입으로 이어지게 하려는 것이다.

**대가와 보완.** 앱을 지웠다 깔면 새 비회원이 되어 제한을 우회할 수 있다. 같은 IP의 비회원 합계 제한(하루 30개)으로 대량 우회만 막고, 개인의 소소한 우회는 받아들인다. 비회원 질문 비용은 3개 × 약 10원이라 손해가 작다.

## 10. 다른 문서에 반영할 것

- 11: `app.refresh_token`, `app.guest`, `app.agent_turn_event` 추가, `agent_session.guest_id` (반영 완료).
- 00: 인프라에 AWS WAF, Secrets Manager(서명 키) 추가 (반영 완료).

## 11. 결정 사항 (처음엔 열린 질문)

- 리프레시 토큰 수명: 90일, 쓸 때마다 연장 (상훈 결정, 2026-12-17).
- 비회원 "1회 판정 체험": 정책 1개만. 그 정책의 확인 필요 답하기는 허용 (상훈 결정, 2026-12-17).
