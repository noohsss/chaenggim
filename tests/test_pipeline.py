"""LLM 대신 가짜 응답으로 파이프라인(변환 → 검증 → 2회 비교 → 평가)을 확인한다."""

import json

import pytest

from chaenggim.extract.claude import PRICE_IN, PRICE_OUT, LLMCall
from chaenggim.extract.evaluate import evaluate
from chaenggim.extract.llm_schema import ExtractionOutput
from chaenggim.extract.pipeline import run_extraction
from chaenggim.extract.segments import Segment

from .conftest import FIX

SEG = "sg_youth_allowance_2026_2"


def gold_as_llm_output(gold_json: dict, tamper=None) -> ExtractionOutput:
    def node(n):
        d = {k: n[k] for k in ("id", "kind", "label", "how_to_check", "field", "op", "value") if k in n}
        if n.get("evidence"):
            d["segment_id"] = n["evidence"][0]["segment_id"]
            d["quote"] = n["evidence"][0]["quote"]
        for k in ("all", "any"):
            if k in n:
                d[k] = [node(c) for c in n[k]]
        if "not" in n:
            d["not"] = node(n["not"])
        return d

    def hint(h):
        d = {
            "label": h["label"],
            "reason": h.get("reason"),
            "segment_id": h["evidence"][0]["segment_id"],
            "quote": h["evidence"][0]["quote"],
        }
        if h.get("when"):
            d["when"] = node(h["when"])
        return d

    out = {
        "reference_date": gold_json["reference_date"]["value"],
        "reference_date_type": gold_json["reference_date"]["type"],
        "conditions": [node(c) for c in gold_json["root"]["all"]],
        "selection": [hint(h) for h in gold_json["selection"]],
        "documents": [hint(h) for h in gold_json["documents"]],
        "maintenance": [hint(h) for h in gold_json["maintenance"]],
        "tables": [
            {
                "table": t,
                "segment_id": SEG,
                "quote": "건강보험료 본인부담금",
                "rows": [{"key": k.split("|"), "value": v} for k, v in rows.items()],
            }
            for t, rows in gold_json["tables"].items()
        ],
    }
    if tamper:
        tamper(out)
    return ExtractionOutput.model_validate(out)


def fake_llm(outputs):
    it = iter(outputs)

    def call(system, user):
        assert "필드 사전" in user
        return LLMCall(output=next(it), input_tokens=12000, output_tokens=3000, seconds=0.1)

    return call


@pytest.fixture
def segs(notice_text):
    return [Segment(id=SEG, heading="전체", text=notice_text)]


def test_perfect_extraction_matches_gold(youth_allowance, segs):
    g = json.loads((FIX / "youth_allowance_2026_2.gold.json").read_text())
    o = gold_as_llm_output(g)
    run = run_extraction(segs, policy_id="policy:서울_청년수당", notice_version_id="nv", llm=fake_llm([o, o]))
    assert run.report.dropped == [] and run.report.run_diff == [] and run.convert_problems == []
    ev = evaluate(run.condition_set, youth_allowance, n_profiles=500)
    assert ev.leaf_precision == ev.leaf_recall == 1.0
    assert ev.judge_agreement == 1.0
    assert round(run.cost_usd, 4) == round(2 * (12000 * PRICE_IN + 3000 * PRICE_OUT) / 1e6, 4)


def test_wrong_threshold_shows_up_in_eval_and_run_diff(youth_allowance, segs):
    g = json.loads((FIX / "youth_allowance_2026_2.gold.json").read_text())

    def wrong_age(out):  # 1차 실행이 나이 하한을 잘못 옮김
        out["conditions"][1]["any"][0]["value"] = ["1992-05-01", "2007-05-31"]

    run = run_extraction(
        segs,
        policy_id="p",
        notice_version_id="nv",
        llm=fake_llm([gold_as_llm_output(g, wrong_age), gold_as_llm_output(g)]),
    )
    assert run.report.run_diff  # 2회 실행 불일치로 검수 우선
    assert any("1992" in f for f in run.report.number_flags)  # 인용에 없는 숫자
    ev = evaluate(run.condition_set, youth_allowance, n_profiles=1000)
    assert ev.judge_agreement < 1.0


def test_fabricated_quote_is_dropped(youth_allowance, segs):
    g = json.loads((FIX / "youth_allowance_2026_2.gold.json").read_text())

    def fake_quote(out):
        out["conditions"][8]["quote"] = "실업급여를 받은 적이 있는 자"

    run = run_extraction(
        segs,
        policy_id="p",
        notice_version_id="nv",
        runs=1,
        llm=fake_llm([gold_as_llm_output(g, fake_quote)]),
    )
    assert "c9" in run.report.dropped


def test_strip_fence_accepts_plain_and_fenced_json():
    from chaenggim.extract.claude import _strip_fence

    assert _strip_fence('{"a": 1}') == '{"a": 1}'
    assert _strip_fence('```json\n{"a": 1}\n```') == '{"a": 1}'
