# 11. DB 설계 (통합)

> v0.1 초안 · 2026-12-17
> 01~10 문서에 흩어진 테이블을 하나의 PostgreSQL 설계로 묶는다. 컬럼 하나하나는 각 모듈 문서가 기준이고, 이 문서는 스키마 구분, 이름 통일, 키·관계, 공통 규칙, 암호화, 보관 기간을 정한다.
> 상훈 결정 (2026-12-17): 모듈별 스키마 + 쓰기 권한 분리, ID는 UUIDv7, 이벤트는 DB outbox, 민감 정보는 앱 암호화 + AWS KMS.

## 1. 기본 환경

| 항목 | 내용 |
| --- | --- |
| DB | AWS RDS PostgreSQL 18, 서울 리전 (00 판단 4) |
| 확장 | `vector`(pgvector), `pg_bigm`(한국어 키워드), `pg_trgm`(별칭 비슷한 글자 찾기) |
| 저장 암호화 | RDS 저장 암호화 켬 (디스크·백업·스냅숏) |
| ORM·마이그레이션 | SQLAlchemy 2 + Alembic. 운영 도구(SQLAdmin)와 같은 모델 코드를 쓴다 |
| 백업 | RDS 자동 백업 7일 + 시점 복구. 원본 파일은 S3 (버전 관리 켬) |

## 2. 스키마와 쓰기 권한

| 스키마 | 쓰는 모듈 (DB 역할) | 테이블 |
| --- | --- | --- |
| `ingest` | 수집 워커 (`role_ingest`) | `policy_source`, `policy`, `policy_source_link`, `policy_alias`, `source_adapter`, `crawl_run`, `fetch_log`, `notice`, `notice_watch`, `raw_file`, `notice_version`, `document_text`, `segment` |
| `extract` | 조건 추출 워커 (`role_extract`) | `field_dictionary`, `reference_table`, `extraction_run`, `condition_set`, `condition_flag`, `condition_evidence`, `condition_field_index`, `review_action` |
| `judge` | 앱 API의 판정 부분 (`role_app`) | `eligibility_result`, `eligibility_history`, `policy_conflict` |
| `rag` | RAG 워커 (`role_rag`) | `chunk` |
| `app` | 앱 API (`role_app`) | `app_user`, `auth_identity`, `device`, `consent`, `profile_value`, `board_item`, `checklist_item`, `notification`, `notification_pref`, `error_report`, `agent_session`, `agent_turn`, `agent_tool_call`, `pending_action`, `turn_feedback`, `refresh_token`, `guest`, `agent_turn_event` (12 9장) |
| `ops` | 운영 도구 (`role_ops`) | `ops_task`, `admin_user`, `admin_audit_log` |
| `platform` | 모든 모듈 (쓰기는 정해진 함수로만) | `event_outbox`, `event_consumption`, `llm_usage` |
| `agent_ckpt` | 에이전트 (LangGraph 체크포인터) | 라이브러리가 만드는 체크포인트 테이블 (10 2장) |

규칙:

- 모든 역할은 다른 스키마를 **읽기만** 할 수 있다. 쓰기는 자기 스키마와 `platform`의 정해진 함수뿐이다.
- 운영 도구가 다른 모듈의 데이터를 바꿀 때(조건 세트 배포, 수동 공고 등록)는 DB를 직접 쓰지 않고 그 모듈의 함수·이벤트를 부른다 (09 판단 5). 예외는 운영자 입력이 원래 소유인 `field_dictionary`, `reference_table`, `policy_alias`, `policy_conflict`로, 이 넷은 `role_ops`에 쓰기 권한을 준다.
- 운영 도구는 `app` 스키마의 암호화 열을 읽어도 복호화 권한(KMS)이 없다 (7장).

## 3. 앞 문서에서 바뀐 이름

| 앞 문서 | 통합 후 | 이유 |
| --- | --- | --- |
| 01 `review_queue_item` | `ops.ops_task` | 운영 작업함 하나로 (09 판단 1) |
| 00 `condition` | `extract.condition_set` | 공고 버전별 조건 묶음 (06) |
| 00 `profile` | `app.profile_value` | 값 + 출처 + 시점 (07 3장) |
| 00 `user` | `app.app_user` | `user`는 PostgreSQL 예약어 |
| 00 `board_item`, `doc_checklist` | `app.board_item`, `app.checklist_item` | |
| 00 `conversation`, 08 `qa_session`·`qa_message`·`qa_feedback` | `app.agent_session`·`agent_turn`·`turn_feedback` | 질문하기가 에이전트의 한 경로가 됨 (10 10장) |

## 4. 관계도

```mermaid
erDiagram
    policy ||--o{ policy_source_link : "묶음"
    policy_source ||--o{ policy_source_link : ""
    policy ||--o{ notice : "정책×연도×회차"
    notice ||--o{ notice_version : "버전"
    notice ||--o{ raw_file : "원본"
    notice_version ||--o{ document_text : "파일별 텍스트"
    document_text ||--o{ segment : "조항"
    notice_version ||--o| condition_set : "조건 세트"
    condition_set ||--o{ condition_evidence : "근거"
    segment ||--o{ condition_evidence : ""
    segment ||--o{ chunk : "검색 단위"
    app_user ||--o{ profile_value : "프로필"
    app_user ||--o{ eligibility_result : "판정"
    condition_set ||--o{ eligibility_result : ""
    app_user ||--o{ board_item : "보드"
    board_item ||--o{ checklist_item : "서류"
    app_user ||--o{ agent_session : "대화"
    agent_session ||--o{ agent_turn : ""
    agent_turn ||--o{ agent_tool_call : ""
    app_user ||--o{ error_report : "신고"
    error_report ||--o| ops_task : "작업"
```

## 5. 공통 규칙

| 규칙 | 내용 |
| --- | --- |
| ID | `uuid` 기본값 `uuidv7()` (PostgreSQL 18 내장). 외부 시스템 ID(온통청년 정책 ID 등)는 `external_id` 열에 따로 |
| 시각 | 모두 `timestamptz`, UTC로 저장. 화면 표시는 KST |
| 상태 값 | PostgreSQL enum 대신 `text` + `CHECK` 제약. 값 추가가 마이그레이션 한 줄로 끝난다 |
| JSON | 조건 트리, 판정 결과, 에이전트 응답은 `jsonb`. 앱에서 JSON 스키마로 검사한 뒤 저장. 자주 찾는 값은 별도 열이나 펼친 테이블로 (`condition_evidence`, `condition_field_index`) |
| 불변 테이블 | `raw_file`, `notice_version`, `document_text`, `segment`, 배포된 `condition_set`은 내용 수정 금지. 트리거로 `UPDATE`를 막고 상태 열만 바꿀 수 있게 한다 |
| 삭제 | 정책 데이터는 지우지 않고 상태로 표시. 사용자 데이터는 탈퇴·삭제 요청 시 실제로 지운다 (8장) |
| 이름 | 테이블은 단수형 영어 `snake_case`, 외래키는 `{테이블}_id` |

## 6. 이벤트 (outbox)

```text
platform.event_outbox
  id uuid (uuidv7), type text, aggregate_id uuid, payload jsonb, created_at timestamptz
platform.event_consumption
  event_id uuid, consumer text, status text (done/failed), attempts int, last_error text, processed_at timestamptz
  PRIMARY KEY (event_id, consumer)
```

- 이벤트를 만드는 쪽은 **데이터 저장과 같은 트랜잭션에서** `event_outbox`에 한 줄을 쓴다.
- 받는 쪽 워커는 몇 초마다 자기가 처리하지 않은 이벤트를 `FOR UPDATE SKIP LOCKED`로 가져가 처리하고 `event_consumption`에 기록한다. 같은 이벤트를 두 번 받아도 결과가 같게 처리 함수를 만든다(멱등).
- 5번 실패하면 `failed`로 두고 운영 작업함에 `ops_task`를 만든다.
- 처리 끝난 이벤트는 30일 뒤 지운다.
- 이벤트 종류: `notice_version.created`, `condition_set.ready_for_review`, `condition_set.published`, `eligibility.changed`, `qa.profile_hint_accepted`, `qa.feedback_negative`, `extraction.budget_exceeded`, `policy.discovered` (01·06·07·08 문서).

## 7. 민감 정보 암호화

| 대상 | 테이블.열 | 복호화할 수 있는 곳 |
| --- | --- | --- |
| 소득·재산·건보료 값 (구간, 정확한 금액) | `app.profile_value.value_enc` (필드가 민감 목록일 때) | 앱 API의 판정·프로필 부분 |
| 생년월일 | `app.profile_value.value_enc` | 앱 API |
| 운영자 OTP 비밀키 | `ops.admin_user.totp_secret_enc` | 운영 도구 로그인 부분 |
| 텔레그램 봇 토큰, API 키 | DB에 두지 않음. 환경 변수(비밀 저장소) | |

방식:

- **봉투 암호화:** 값마다 데이터 키로 AES-256-GCM 암호화하고, 데이터 키는 AWS KMS의 마스터 키로 암호화해 함께 저장한다. 데이터 키는 메모리에 짧게 캐시해 KMS 호출을 줄인다.
- KMS 키 사용 권한은 앱 API와 운영 도구 로그인 부분의 IAM 역할에만 준다. 수집·추출·RAG 워커와 운영 도구의 일반 화면에는 주지 않는다.
- 암호화 열은 DB에서 검색·정렬할 수 없다. 판정은 앱 메모리에서 하므로 문제없다 (07 판단 1).
- `eligibility_result.result`, `error_report.snapshot`에는 원값 대신 표시용 문구만 저장한다 (07 10장). 그래서 이 두 테이블은 암호화하지 않는다.
- 키 교체: KMS 자동 교체를 켠다. 이전 키로 암호화된 값도 KMS가 풀 수 있어 재암호화는 급하지 않다.

## 8. 보관과 삭제

| 데이터 | 보관 | 근거 |
| --- | --- | --- |
| 정책·공고·원본·버전·조항·조건 세트 | 계속 (지난 공고는 상태로 표시) | 판정 근거 재현 (01 판단 6) |
| `fetch_log` | 90일 | 수집 디버깅 |
| `crawl_run`, `extraction_run` | 1년 | 품질·비용 추적 |
| 프로필, 보드, 판정 결과 | 탈퇴 또는 사용자 삭제 요청까지. 2년 미접속 시 알림 후 삭제 | 기획 06 정책 4-3 |
| `agent_turn`, `agent_tool_call`, LangGraph 체크포인트 | 90일 | 08 결정 |
| `turn_feedback`이 달린 턴 | 동의 시 1년 | 08 결정, 기획 06 정책 4-3 |
| `error_report` | 처리 후 1년. 탈퇴 시 사용자 연결을 끊고(익명화) 스냅샷만 남김 | 오류 분석 |
| `admin_audit_log` | 1년 이상 (구현 전 법 기준 확인) | 09 7장 |
| `event_outbox` | 처리 후 30일 | |
| `llm_usage` | 1년 | 비용 추적 |

- 매일 새벽 보관 기간 작업이 기간 지난 행을 지운다. 지운 건수를 운영 현황(09 3장)에 보여 준다.
- **사용자 삭제(F-20):** `app` 스키마의 그 사용자 행을 모두 지우고(외래키 `ON DELETE CASCADE`), `judge.eligibility_result`도 지운다. `error_report`는 익명화한다. 체크포인트는 세션 ID로 찾아 지운다. 백업에 남은 데이터는 백업 보관 기간(7일)이 지나면 사라진다는 것을 개인정보 처리방침에 적는다.

## 9. 주요 색인

| 테이블 | 색인 | 쓰는 곳 |
| --- | --- | --- |
| `ingest.notice` | `(policy_id, year, round)` 고유, `official_notice_no` | 공고 찾기, 공고번호 묶기 |
| `ingest.raw_file` | `sha256` | 같은 파일 한 번만 저장 |
| `ingest.notice_version` | `(notice_id, version_no)` 고유 | 최신 버전 |
| `extract.condition_set` | `(notice_version_id)`, 부분 색인 `WHERE status = 'published'` | 판정용 최신 세트 |
| `extract.condition_field_index` | `(field)` | 프로필 변경 시 재계산 대상 (07 6장) |
| `judge.eligibility_result` | `(user_id, policy_id)` 고유, `(policy_id)` | 카드, 추천, 일괄 재계산 |
| `rag.chunk` | `gin (text gin_bigm_ops)`, `hnsw (embedding vector_cosine_ops)`, `(policy_id, is_latest)` | 08 4장 검색 |
| `app.profile_value` | `(user_id, field)` 고유 | 프로필 |
| `app.board_item` | `(user_id, stage)`, `(policy_id)` | 보드, 마감 알림 |
| `ops.ops_task` | `(status, priority, due_at)` | 작업함 |
| `platform.event_outbox` | `(created_at)`, `(type)` | 워커 폴링 |

## 10. 규모 어림 (MVP 1년)

| 데이터 | 어림 |
| --- | --- |
| 정책·공고·버전 | 정책 30개 × 공고 연 2~3건 × 버전 몇 개 → 수백 행 |
| 조항·청크 | 공고당 수십~수백 → 수만 행, 벡터 768차원 × 수만 = 수백 MB 이하 |
| 사용자 | 1,000~1만 명 |
| 판정 결과 | 사용자 × 정책 30 → 최대 30만 행 |
| 대화 | 월 1만 턴 × 90일 보관 → 3만 턴 |

작은 RDS 인스턴스 하나로 충분한 규모다. 파티셔닝은 하지 않는다. `fetch_log`, `llm_usage`가 커지면 월 단위 파티션을 검토한다.

## 판단 근거 (왜 이렇게 설계했나)

### 판단 1. DB는 하나, 스키마는 모듈별로 나누고 쓰기 권한을 DB가 강제한다

**상황.** 문서마다 "이 테이블은 이 모듈만 쓴다"고 정했다(00 4장). 그런데 같은 DB, 같은 코드베이스면 수집 워커 코드가 실수로 판정 테이블을 고쳐도 막을 장치가 없다.

**검토한 선택지.** (1) 모듈마다 DB를 따로, (2) DB 하나에 스키마 하나, (3) DB 하나에 모듈별 스키마 + DB 역할로 쓰기 권한 분리.

**결정.** (3) (상훈 결정).

**이유.** (1)은 모듈 경계가 가장 확실하지만, "정책 메타 필터 + 벡터 검색"처럼 모듈을 가로지르는 조회를 한 쿼리로 못 하고, 운영할 DB가 여럿이 된다(00 판단 5와 반대). (2)는 단순하지만 소유 규칙을 코드 리뷰로만 지켜야 한다. (3)은 조회는 자유롭게 하면서 쓰기는 DB가 거절해 준다. 규칙을 사람의 주의가 아니라 시스템이 지키게 하는 것이다. 나중에 한 모듈을 별도 서비스로 떼어 낼 때도 스키마 단위로 옮기면 된다.

### 판단 2. ID는 UUIDv7

**상황.** 정책 상세는 웹으로 공유되고(기획 01), 앱 API 주소에도 ID가 들어간다.

**결정.** UUIDv7을 PostgreSQL 18 내장 함수로 만든다 (상훈 결정).

**이유.** 자동 증가 숫자는 주소만 보고 "정책이 몇 개인지", "사용자가 몇 명인지" 추측할 수 있고, 숫자를 바꿔 다른 사람 데이터를 찔러 보는 공격의 출발점이 된다. 무작위 UUID(v4)는 이 문제가 없지만 값이 흩어져 색인에 넣을 때 성능이 떨어진다. v7은 앞부분이 시간이라 거의 순서대로 들어가서 자동 증가 숫자에 가까운 색인 성능을 낸다. PostgreSQL 18부터 DB가 직접 만들어 주므로 라이브러리도 필요 없다.

### 판단 3. 이벤트는 같은 트랜잭션의 outbox 테이블로

**상황.** 수집 → 조건 추출 → 판정 재계산 → 알림이 이벤트로 이어진다. "새 버전은 저장됐는데 이벤트가 사라진" 경우, 조건 추출이 안 돌아 사용자는 옛 조건으로 판정을 받는다. 반대로 "이벤트는 나갔는데 저장은 실패한" 경우, 없는 버전을 처리하려다 오류가 난다.

**결정.** 데이터 저장과 이벤트 기록을 같은 DB 트랜잭션에서 한다(outbox 패턴). 워커는 테이블을 읽어 처리한다 (상훈 결정).

**이유.** 같은 트랜잭션이면 "둘 다 되거나 둘 다 안 되거나"가 DB 수준에서 보장된다. 메시지 큐(AWS SQS)를 쓰면 DB와 큐가 다른 시스템이라 이 보장을 따로 만들어야 하고, 결국 outbox가 다시 필요하다. MVP 이벤트는 하루 수백 건이라 테이블 폴링으로 충분하다. 받는 쪽은 같은 이벤트를 두 번 받아도 괜찮게(멱등) 만들어, 워커가 중간에 죽어도 다시 처리하면 된다.

**대가와 보완.** 폴링 주기만큼 지연이 있고(수 초), 규모가 커지면 DB에 부담이 된다. 그때는 outbox를 읽어 SQS로 옮겨 싣는 중계기를 붙이면 되고, 이벤트를 만드는 쪽 코드는 바꾸지 않아도 된다.

### 판단 4. 민감 정보는 앱이 암호화하고 열쇠는 KMS가 갖는다

**상황.** 기획에서 소득·재산 암호화를 약속했고(06 정책 4-2), 운영자에게도 원값을 보여 주지 않기로 했다(09 판단 4). 정확한 건보료도 저장하기로 했다(07 판단 3).

**검토한 선택지.** (1) RDS 저장 암호화만, (2) DB 함수(pgcrypto), (3) 앱 암호화 + AWS KMS.

**결정.** (3)에 (1)을 더한다 (상훈 결정).

**이유.** (1)은 디스크를 들고 가는 경우만 막고, DB에 접속할 수 있는 사람에게는 값이 그대로 보인다. 운영 도구가 DB를 직접 읽는 구조라 운영자에게 원값을 숨기려면 부족하다. (2)는 쿼리에 열쇠를 실어 보내야 해서 DB 로그나 모니터링에 열쇠가 남을 위험이 있다. (3)은 "DB에 접근할 수 있는 권한"과 "값을 풀 수 있는 권한"을 분리한다. DB가 통째로 유출돼도 암호문뿐이고, 풀 수 있는 곳은 KMS 권한을 받은 앱 API뿐이다. 열쇠 사용 기록도 KMS에 남는다.

**대가와 보완.** 암호화한 값은 DB에서 검색할 수 없다. 챙김은 판정을 앱 메모리의 순수 함수로 하므로(07 판단 1) 이 제약이 문제가 되지 않는다. 앞선 결정이 이 결정을 가능하게 만든 경우다.

### 판단 5. 근거가 되는 데이터는 고치지 않는다

원본 파일, 공고 버전, 조항, 배포된 조건 세트는 트리거로 수정을 막는다. 판정 카드와 답변은 "그 시점의 원문 몇 번째 글자"를 가리키는데, 원문이나 조항이 나중에 바뀌면 인용 위치가 어긋난다. 고쳐야 할 일이 생기면 새 버전을 만든다. 오류 신고 스냅샷(07 판단 7)과 함께, 언제든 "그때 왜 그렇게 판정했는지"를 다시 보여 줄 수 있게 하는 장치다.

### 판단 6. 상태 값은 enum 대신 text + CHECK

수집 상태(`ok`, `partial`, ...), 조건 세트 상태, 작업 종류처럼 값이 자주 늘어나는 열이 많다. PostgreSQL enum은 값 추가는 되지만 이름 변경과 삭제가 번거롭고, 트랜잭션 안에서 다루기 까다롭다. `text` + `CHECK` 제약은 같은 검증을 하면서 마이그레이션 한 줄로 바꿀 수 있다. 초기 서비스는 상태 종류가 자주 바뀌므로 바꾸기 쉬운 쪽을 택했다.

## 11. 다른 문서에 반영할 것

- 01 8장, 08 10장에 이름 변경 표시 (반영 완료)
- 기획 06 정책 4-3: 백업에 남은 데이터의 삭제 시점 문구 추가 (반영 완료)
- 앱 API(12)에서 추가된 테이블: `app.refresh_token`(토큰 해시만), `app.guest`(90일 미사용 시 삭제), `app.agent_turn_event`(90일), `agent_session.guest_id`

## 12. 결정 사항 (처음엔 열린 질문)

- [x] RDS → MVP는 작은 인스턴스 단일 AZ + 자동 백업, 공개 출시 때 다중 AZ로 전환 (상훈 확정, 2026-12-17)
- [x] 개발·스테이징 데이터 → `ingest`·`extract`·`rag` 스키마(공개 정책 데이터)만 운영에서 복사, `app`·`judge`·`ops`는 페르소나 기반 가짜 데이터 (상훈 확정, 2026-12-17)
