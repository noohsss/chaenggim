# 챙김

청년 정책을 신청부터 유지까지 챙겨 주는 앱. 찾기·추천을 넘어, 내가 받을 수 있는지 **공고 원문 근거와 함께** 판정하고, 신청 준비와 마감·의무를 챙긴다.

- 자격 판정은 사람이 검수한 조건으로 규칙 엔진이 계산하고, LLM(Gemini)은 조건 초안 추출과 설명만 맡는다.
- 모든 조건과 답변은 공고 원문 인용을 가지며, 인용은 코드가 원문과 글자 단위로 대조한다.
- 판정은 충족·미충족·확인 필요의 3값이다. 모르면 "확인 필요"라고 말한다.

## 문서

- [기획문서](docs/planning/README.md): 서비스 기획, 페르소나, 요구사항, 화면
- [설계문서](docs/design/README.md): 아키텍처, 수집, 조건 추출, 판정 엔진, RAG, 에이전트, DB, 앱 API. 결정마다 판단 근거를 적었다.

## 개발

```bash
uv sync
uv run python scripts/fetch_fixtures.py   # 테스트용 공고 원문 받기 (저장소에는 넣지 않음)
uv run pytest
uv run ruff check . && uv run ruff format --check . && uv run mypy src
```

작업 규칙은 [CLAUDE.md](CLAUDE.md), 반복 작업 절차는 [.claude/skills/](.claude/skills/)에 있다.

## 공고 원문 출처

테스트에 쓰는 공고는 게시처에서 받아 쓴다. 정답 조건 세트(`tests/fixtures/*.gold.json`)에는 판정 근거로 짧게 인용한 문장만 담았다.

- 서울특별시, 「2026년 서울 청년수당 참여자 추가모집 공고」(서울특별시 공고 제2026-1618호), 청년몽땅정보통. 공공누리 제4유형.
