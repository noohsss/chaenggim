"""Gemini 호출. LLM 의존은 이 파일에만 둔다."""

from __future__ import annotations

import os
import time
from dataclasses import dataclass

from chaenggim.extract.llm_schema import ExtractionOutput

MODEL = "gemini-3.6-flash"
# 가격 (00 5-1, 100만 토큰당 달러). 구현 시점 가격을 다시 확인한다.
PRICE_IN = 0.75
PRICE_OUT = 3.75


@dataclass
class LLMCall:
    output: ExtractionOutput
    input_tokens: int
    output_tokens: int
    seconds: float

    @property
    def cost_usd(self) -> float:
        return self.input_tokens / 1e6 * PRICE_IN + self.output_tokens / 1e6 * PRICE_OUT


def extract_with_gemini(
    system: str, user: str, *, model: str = MODEL, thinking_level: str = "medium"
) -> LLMCall:
    from google import genai
    from google.genai import types

    client = genai.Client(api_key=os.environ["GEMINI_API_KEY"])
    cfg = types.GenerateContentConfig(
        system_instruction=system,
        response_mime_type="application/json",
        response_json_schema=ExtractionOutput.model_json_schema(by_alias=True),
        thinking_config=types.ThinkingConfig(thinking_level=thinking_level),
    )
    t0 = time.monotonic()
    last_err: Exception | None = None
    for _ in range(2):  # 스키마 불일치는 1회 재시도 (06 7장 3단계)
        resp = client.models.generate_content(model=model, contents=user, config=cfg)
        try:
            out = ExtractionOutput.model_validate_json(resp.text or "")
        except Exception as e:
            last_err = e
            continue
        u = resp.usage_metadata
        return LLMCall(
            output=out,
            input_tokens=(u.prompt_token_count or 0) if u else 0,
            output_tokens=((u.candidates_token_count or 0) + (u.thoughts_token_count or 0)) if u else 0,
            seconds=time.monotonic() - t0,
        )
    raise RuntimeError(f"스키마에 맞는 결과를 못 받음: {last_err}")
