"""Claude 호출. 조건 추출의 LLM 의존은 이 파일에만 둔다."""

from __future__ import annotations

import json
import time
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any, Literal

from pydantic import ValidationError

from chaenggim.extract.llm_schema import ExtractionOutput

MODEL = "claude-haiku-5-5"
# 가격 (00 5-1, 100만 토큰당 달러). 요청 입력이 10만 토큰을 넘으면 비싼 구간. 구현 시점 가격을 다시 확인한다.
PRICE_IN = 0.10
PRICE_OUT = 0.50
PRICE_IN_LONG = 0.50
PRICE_OUT_LONG = 2.50
LONG_INPUT = 100_000
MAX_TOKENS = 32000

# 출력 스키마는 재귀(all/any/not 안에 같은 노드)라 API의 구조화 출력(재귀 미지원)을 쓰지 않는다.
# 대신 스키마를 지시문에 붙이고, 코드가 Pydantic으로 검증해 어긋나면 오류를 알려 주고 1회 다시 받는다.
_SCHEMA_NOTE = (
    "\n출력 형식\n"
    "- 설명 없이 JSON 객체 하나만 출력한다. 코드 블록(```)으로 감싸지 않는다.\n"
    "- JSON은 아래 스키마를 따른다.\n"
)


def request_cost(input_tokens: int, output_tokens: int) -> float:
    """요청 하나의 비용. 가격 구간은 요청마다 입력 토큰으로 정한다."""
    if input_tokens > LONG_INPUT:
        return input_tokens / 1e6 * PRICE_IN_LONG + output_tokens / 1e6 * PRICE_OUT_LONG
    return input_tokens / 1e6 * PRICE_IN + output_tokens / 1e6 * PRICE_OUT


@dataclass
class Usage:
    """요청마다의 (입력, 출력) 토큰. 실패한 호출도 비용 기록에 남긴다 (00 판단 7)."""

    requests: list[tuple[int, int]] = field(default_factory=list)

    @property
    def input_tokens(self) -> int:
        return sum(i for i, _ in self.requests)

    @property
    def output_tokens(self) -> int:
        return sum(o for _, o in self.requests)

    @property
    def cost_usd(self) -> float:
        return sum(request_cost(i, o) for i, o in self.requests)


@dataclass
class LLMCall:
    output: ExtractionOutput
    input_tokens: int
    output_tokens: int
    seconds: float
    usage: Usage | None = None

    @property
    def cost_usd(self) -> float:
        if self.usage is not None:
            return self.usage.cost_usd
        return request_cost(self.input_tokens, self.output_tokens)


class ExtractionError(RuntimeError):
    """추출 실패. 이미 쓴 토큰을 함께 들고 간다 (06 7장 3단계: 운영자 직접 입력 큐로)."""

    def __init__(self, message: str, usage: Usage) -> None:
        super().__init__(message)
        self.usage = usage


def _text_of(resp: Any) -> str:
    return "".join(b.text for b in resp.content if getattr(b, "type", None) == "text")


def _strip_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    return t.strip()


def _error_summary(e: ValidationError) -> str:
    """오류 위치와 종류만. 모델 출력(공고 인용)은 넣지 않는다."""
    return "; ".join(f"{'.'.join(str(x) for x in err['loc'])}: {err['type']}" for err in e.errors()[:20])


def _default_client() -> Any:
    import anthropic

    return anthropic.Anthropic()  # ANTHROPIC_API_KEY 환경 변수


def extract_with_claude(
    system: str,
    user: str,
    *,
    model: str = MODEL,
    effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium",
    client_factory: Callable[[], Any] = _default_client,
) -> LLMCall:
    client = client_factory()
    schema = json.dumps(ExtractionOutput.model_json_schema(by_alias=True), ensure_ascii=False)
    sys_prompt = system + _SCHEMA_NOTE + schema
    messages: list[dict[str, Any]] = [{"role": "user", "content": user}]
    t0 = time.monotonic()
    usage = Usage()
    last_err = ""
    for _ in range(2):  # 스키마 불일치는 1회 재시도 (06 7장 3단계)
        with client.messages.stream(
            model=model,
            max_tokens=MAX_TOKENS,
            system=sys_prompt,
            messages=messages,
            thinking={"type": "adaptive"},
            output_config={"effort": effort},
        ) as stream:
            resp = stream.get_final_message()
        usage.requests.append((resp.usage.input_tokens, resp.usage.output_tokens))
        if resp.stop_reason == "refusal":
            raise ExtractionError("모델이 요청을 거절함 (stop_reason=refusal)", usage)
        if resp.stop_reason == "max_tokens":
            raise ExtractionError(f"출력 상한({MAX_TOKENS} 토큰)에 닿아 결과가 잘림", usage)
        text = _text_of(resp)
        try:
            out = ExtractionOutput.model_validate_json(_strip_fence(text))
        except ValidationError as e:
            last_err = _error_summary(e)
            if text.strip():
                messages.append({"role": "assistant", "content": text})
            messages.append(
                {
                    "role": "user",
                    "content": f"스키마 검증 오류가 있다. 고쳐서 JSON만 다시 출력해라.\n{last_err}",
                }
            )
            continue
        return LLMCall(
            output=out,
            input_tokens=usage.input_tokens,
            output_tokens=usage.output_tokens,
            seconds=time.monotonic() - t0,
            usage=usage,
        )
    raise ExtractionError(f"스키마에 맞는 결과를 못 받음: {last_err}", usage)
