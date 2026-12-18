"""조건 추출 파이프라인 (06 7장): 조항 고르기 → LLM 2회 → 코드 검증 → 2회 비교."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, field

from chaenggim.conditions.schema import ConditionSet
from chaenggim.extract.convert import to_condition_set
from chaenggim.extract.gemini import LLMCall, extract_with_gemini
from chaenggim.extract.prompt import SYSTEM, build_user_prompt
from chaenggim.extract.segments import Segment, select_eligibility_segments
from chaenggim.extract.verify import VerifyReport, compare_runs, verify_condition_set


@dataclass
class ExtractionRun:
    condition_set: ConditionSet
    report: VerifyReport
    convert_problems: list[str]
    calls: list[LLMCall] = field(default_factory=list)
    unmapped: list[str] = field(default_factory=list)

    @property
    def cost_usd(self) -> float:
        return sum(c.cost_usd for c in self.calls)


def run_extraction(
    segments: list[Segment],
    *,
    policy_id: str,
    notice_version_id: str,
    runs: int = 2,
    meta: dict | None = None,
    llm: Callable[[str, str], LLMCall] = extract_with_gemini,
) -> ExtractionRun:
    chosen = select_eligibility_segments(segments)
    user = build_user_prompt(chosen, meta)
    seg_text = {s.id: s.text for s in segments}

    calls: list[LLMCall] = []
    sets: list[ConditionSet] = []
    problems: list[str] = []
    for i in range(runs):
        call = llm(SYSTEM, user)
        calls.append(call)
        cs, probs = to_condition_set(
            call.output,
            condition_set_id=f"cs_{notice_version_id}_r{i + 1}",
            notice_version_id=notice_version_id,
            policy_id=policy_id,
        )
        problems += [f"r{i + 1}: {p}" for p in probs]
        sets.append(cs)

    verified, report = verify_condition_set(sets[0], seg_text)
    if len(sets) > 1:
        other, _ = verify_condition_set(sets[1], seg_text)
        report.run_diff = compare_runs(verified, other)
    return ExtractionRun(
        condition_set=verified,
        report=report,
        convert_problems=problems,
        calls=calls,
        unmapped=calls[0].output.unmapped,
    )
