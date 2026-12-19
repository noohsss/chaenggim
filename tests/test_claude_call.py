"""extract_with_claude의 분기를 가짜 클라이언트로 확인한다. 실제 LLM은 부르지 않는다."""

from types import SimpleNamespace

import pytest

from chaenggim.extract.claude import (
    ExtractionError,
    _strip_fence,
    extract_with_claude,
    request_cost,
)

GOOD = '{"reference_date": "2026-05-31", "reference_date_type": "application_end", "conditions": []}'


def _resp(text: str, stop: str = "end_turn", tin: int = 1000, tout: int = 500) -> SimpleNamespace:
    blocks = [SimpleNamespace(type="thinking", thinking=""), SimpleNamespace(type="text", text=text)]
    return SimpleNamespace(
        content=blocks, stop_reason=stop, usage=SimpleNamespace(input_tokens=tin, output_tokens=tout)
    )


class _Stream:
    def __init__(self, resp: SimpleNamespace) -> None:
        self.resp = resp

    def __enter__(self) -> "_Stream":
        return self

    def __exit__(self, *a: object) -> None:
        return None

    def get_final_message(self) -> SimpleNamespace:
        return self.resp


def fake_client(*resps: SimpleNamespace):
    calls: list[dict] = []
    it = iter(resps)

    def stream(**kw):
        calls.append(kw)
        return _Stream(next(it))

    client = SimpleNamespace(messages=SimpleNamespace(stream=stream))
    return (lambda: client), calls


def test_valid_json_returns_on_first_try():
    factory, calls = fake_client(_resp(GOOD))
    out = extract_with_claude("sys", "user", client_factory=factory)
    assert len(calls) == 1
    assert out.output.reference_date == "2026-05-31"
    assert calls[0]["thinking"] == {"type": "adaptive"}
    assert "스키마" in calls[0]["system"]


def test_fenced_json_is_accepted():
    factory, _ = fake_client(_resp(f"```json\n{GOOD}\n```"))
    assert extract_with_claude("s", "u", client_factory=factory).output.conditions == []


def test_schema_error_retries_once_with_error_and_counts_both_requests():
    factory, calls = fake_client(_resp('{"conditions": "x"}', tout=300), _resp(GOOD, tout=400))
    out = extract_with_claude("s", "u", client_factory=factory)
    assert len(calls) == 2
    retry_msgs = calls[1]["messages"]
    assert retry_msgs[1]["role"] == "assistant" and "스키마 검증 오류" in retry_msgs[2]["content"]
    assert out.output_tokens == 700 and out.input_tokens == 2000
    assert out.cost_usd == pytest.approx(2 * request_cost(1000, 0) + request_cost(0, 700))


def test_two_schema_errors_raise_with_usage_and_no_model_text():
    factory, _ = fake_client(_resp('{"conditions": "비밀 인용"}'), _resp('{"conditions": "비밀 인용"}'))
    with pytest.raises(ExtractionError) as ei:
        extract_with_claude("s", "u", client_factory=factory)
    assert len(ei.value.usage.requests) == 2
    assert "비밀 인용" not in str(ei.value)


def test_empty_text_is_not_appended_as_assistant_turn():
    factory, calls = fake_client(_resp(""), _resp(GOOD))
    extract_with_claude("s", "u", client_factory=factory)
    assert all(m["role"] == "user" for m in calls[1]["messages"])


@pytest.mark.parametrize("stop", ["refusal", "max_tokens"])
def test_refusal_and_max_tokens_stop_without_retry(stop):
    factory, calls = fake_client(_resp("", stop=stop))
    with pytest.raises(ExtractionError) as ei:
        extract_with_claude("s", "u", client_factory=factory)
    assert len(calls) == 1 and ei.value.usage.requests == [(1000, 500)]


def test_long_input_uses_higher_price_tier():
    assert request_cost(100_000, 0) == pytest.approx(0.01)
    assert request_cost(100_001, 0) == pytest.approx(100_001 / 1e6 * 0.50)


def test_strip_fence():
    assert _strip_fence('{"a": 1}') == '{"a": 1}'
    assert _strip_fence('```json\n{"a": 1}\n```') == '{"a": 1}'
