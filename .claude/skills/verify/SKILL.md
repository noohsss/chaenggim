---
name: verify
description: 챙김 저장소의 변경을 검증한다. 테스트, 린트, 포맷, 타입 검사와 제품 원칙 점검(근거 인용, 3값 판정, 비밀값, 공고 원문, LLM 호출 위치)을 돌리고 결과를 정리한다. PR 전, 커밋 전, "검증해", "확인해 줘" 요청에 쓴다.
---

# 검증

1장(기계 검사)과 3장(비밀값과 원문)은 `verifier` 에이전트(Haiku 5.5)에게 맡긴다. 파일을 고치지 않고 결과만 보고한다. 2장(원칙 점검)은 판단이 필요해 지휘가 하거나, PR 전이면 `reviewer` 에이전트(Opus 5.5)의 독립 리뷰로 대신한다.

## 1. 기계 검사

공고 원문이 필요한 테스트를 위해 원문이 없으면 먼저 받는다 (게시처 접속이 안 되면 건너뛰고 결과에 적는다).

```bash
uv run python scripts/fetch_fixtures.py
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest -q
```

- 하나라도 실패하면 출력의 핵심 줄을 인용해 보고하고 고친다.
- 고친 뒤에는 실패했던 검사만 다시 돌린다. 전체 재실행은 PR 직전에 한 번.
- 건너뛴 테스트(`-rs`로 확인)가 있으면 이유를 결과에 적는다.

## 2. 원칙 점검 (변경된 파일만)

`git diff main...HEAD --stat`으로 바뀐 파일을 보고 해당하는 항목만 확인한다.

| 바뀐 곳 | 확인할 것 |
| --- | --- |
| `judge/` | DB·네트워크·LLM·`datetime.now()`·`date.today()`를 부르지 않는가. 새 규칙에 경계값 테스트가 있는가. 좁혀짐 속성 테스트가 통과하는가 |
| `extract/` | LLM 출력이 코드 검증(인용 글자 일치, 숫자 근거)을 거치는가. 인용이 틀린 조건을 버리는가 |
| `conditions/`, `fields.py` | 필드를 바꿨다면 `FIELD_DICTIONARY_VERSION`과 design/06 4장 표를 고쳤는가 |
| LLM 호출 | 모듈의 LLM 파일(예: `extract/claude.py`) 밖에서 부르지 않는가. 모델이 Claude인가. 비용 어림이 있는가 |
| 수집 코드 | robots.txt를 확인하는가. 차단 우회, 브라우저 위장이 없는가. 실패 시 fail-closed인가 |
| 사용자 문구 | 한국어 존댓말인가. 판정과 다른 말을 하지 않는가 |

## 3. 비밀값과 원문

```bash
git diff main...HEAD | grep -nEi '(api[_-]?key|secret|token|password)\s*[:=]\s*["'"'"'][^"'"'"']{8,}' || echo "비밀값 패턴 없음"
git diff main...HEAD --name-only | grep -E '\.(pdf|hwp|hwpx)$|fixtures/.*\.txt$' || echo "원문 파일 없음"
```

- 환경 변수 값이 코드, 테스트, 로그 출력에 들어가지 않았는지 본다.
- 공고 원문 파일이 커밋에 들어가지 않았는지 본다.

## 4. 결과 정리

아래 모양으로 짧게 보고한다. PR 설명의 "검증" 칸에 그대로 붙인다.

```text
검증 결과
- ruff: 통과 / mypy: 통과 / pytest: 52 통과, 0 실패, 0 건너뜀
- 원칙 점검: judge 순수 함수 유지, 새 규칙 경계값 테스트 6개
- 비밀값·원문: 없음
- 남은 문제: 없음
```
