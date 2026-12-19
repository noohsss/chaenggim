"""Claude 호출. 조건 추출의 LLM 의존은 이 파일에만 둔다."""

from __future__ import annotations

import json
import time
from dataclasses import dataclass
from typing import Literal

from pydantic import ValidationError

from chaenggim.extract.llm_schema import ExtractionOutput

MODEL = "claude-haiku-5-5"
# 가격 (00 5-1, 100만 토큰당 달러, 입력 10만 토큰 이하 구간). 구현 시점 가격을 다시 확인한다.
PRICE_IN = 0.10
PRICE_OUT = 0.50
MAX_TOKENS = 32000

# 출력 스키마는 재귀(all/any/not 안에 같은 노드)라 API의 구조화 출력(재귀 미지원)을 쓰지 않는다.
# 대신 스키마를 지시문에 붙이고, 코드가 Pydantic으로 검증해 어긋나면 오류를 알려 주고 1회 다시 받는다.
_SCHEMA_NOTE = (
    "\n출력 형식\n"
    "- 설명 없이 JSON 객체 하나만 출력한다. 코드 블록(```)으로 감싸지 않는다.\n"
    "- JSON은 아래 스키마를 따른다.\n"
)


@dataclass
class LLMCall:
    output: ExtractionOutput
    input_tokens: int
    output_tokens: int
    seconds: float

    @property
    def cost_usd(self) -> float:
        return self.input_tokens / 1e6 * PRICE_IN + self.output_tokens / 1e6 * PRICE_OUT


def _text_of(resp: object) -> str:
    blocks = getattr(resp, "content", [])
    return "".join(b.text for b in blocks if getattr(b, "type", None) == "text")


def _strip_fence(text: str) -> str:
    t = text.strip()
    if t.startswith("```"):
        t = t.split("\n", 1)[1] if "\n" in t else ""
        t = t.rsplit("```", 1)[0]
    return t.strip()


def extract_with_claude(
    system: str,
    user: str,
    *,
    model: str = MODEL,
    effort: Literal["low", "medium", "high", "xhigh", "max"] = "medium",
) -> LLMCall:
    import anthropic

    client = anthropic.Anthropic()  # ANTHROPIC_API_KEY 환경 변수
    schema = json.dumps(ExtractionOutput.model_json_schema(by_alias=True), ensure_ascii=False)
    sys_prompt = system + _SCHEMA_NOTE + schema
    messages: list[dict] = [{"role": "user", "content": user}]
    t0 = time.monotonic()
    tin = tout = 0
    last_err: Exception | None = None
    for _ in range(2):  # 스키마 불일치는 1회 재시도 (06 7장 3단계)
        with client.messages.stream(
            model=model,
            max_tokens=MAX_TOKENS,
            system=sys_prompt,
            messages=messages,  # type: ignore[arg-type]
            thinking={"type": "adaptive"},
            output_config={"effort": effort},
        ) as stream:
            resp = stream.get_final_message()
        tin += resp.usage.input_tokens
        tout += resp.usage.output_tokens
        if resp.stop_reason == "refusal":
            raise RuntimeError("모델이 요청을 거절함 (stop_reason=refusal)")
        text = _text_of(resp)
        try:
            out = ExtractionOutput.model_validate_json(_strip_fence(text))
        except ValidationError as e:
            last_err = e
            messages += [
                {"role": "assistant", "content": text},
                {
                    "role": "user",
                    "content": f"스키마 검증 오류가 있다. 고쳐서 JSON만 다시 출력해라.\n{str(e)[:2000]}",
                },
            ]
            continue
        return LLMCall(output=out, input_tokens=tin, output_tokens=tout, seconds=time.monotonic() - t0)
    raise RuntimeError(f"스키마에 맞는 결과를 못 받음: {last_err}")
