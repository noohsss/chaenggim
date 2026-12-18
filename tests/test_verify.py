import pytest

from chaenggim.conditions import ConditionSet
from chaenggim.extract.verify import compare_runs, locate_quote, verify_condition_set

SEG = "sg_youth_allowance_2026_2"


@pytest.fixture
def segments(notice_text):
    return {SEG: notice_text}


def test_locate_quote_ignores_whitespace_only():
    text = "소득요건\n2026년 4월 기준 중위소득  150% 이하"
    s, e = locate_quote(text, "2026년 4월 기준 중위소득 150% 이하")
    assert text[s:e] == "2026년 4월 기준 중위소득  150% 이하"
    assert locate_quote(text, "2026년 4월 기준 중위소득 160% 이하") is None


def test_gold_set_passes_and_gets_offsets(youth_allowance, segments):
    cs, rep = verify_condition_set(youth_allowance, segments)
    assert rep.dropped == []
    assert rep.missing_evidence == []
    ev = cs.root.all_[0].evidence[0]
    assert ev.start is not None and segments[SEG][ev.start : ev.end] == ev.quote


def test_changed_quote_drops_condition(youth_allowance, segments):
    bad = youth_allowance.model_copy(deep=True)
    bad.root.all_[0].evidence[0].quote = "신청일 기준, 주민등록상 경기도 거주자"
    cs, rep = verify_condition_set(bad, segments)
    assert "c1" in rep.dropped
    assert all(c.id != "c1" for c in cs.root.all_)


def test_number_not_in_quote_is_flagged(youth_allowance, segments):
    bad = youth_allowance.model_copy(deep=True)
    c2a = bad.root.all_[1].any_[0]
    c2a.value = ["1990-05-01", "2007-05-31"]  # 원문은 1991
    _, rep = verify_condition_set(bad, segments)
    assert any("1990" in f for f in rep.number_flags)


def test_compare_runs(youth_allowance):
    other = youth_allowance.model_copy(deep=True)
    other.root.all_[0].value = "41"
    diff = compare_runs(youth_allowance, other)
    assert len(diff) == 2


def test_gold_validates_as_condition_set(youth_allowance):
    assert isinstance(youth_allowance, ConditionSet)
