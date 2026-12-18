from datetime import date

import pytest

from chaenggim.conditions import ConditionSet
from chaenggim.judge import R, judge, profile_from_plain
from chaenggim.judge.profile import ProfileValue, Source

from .conftest import BASE, TODAY


def run(cs, **overrides):
    data = {**BASE, **overrides}
    data = {k: v for k, v in data.items() if v is not ...}
    return judge(cs, profile_from_plain(data), TODAY)


def cond(res, cid):
    return next(c for c in res.conditions if c.id == cid)


def test_base_profile_is_eligible(youth_allowance):
    res = run(youth_allowance)
    assert res.status == "eligible"
    assert all(c.result is R.MET for c in res.conditions)
    assert res.next_question is None


def test_every_condition_has_evidence(youth_allowance):
    res = run(youth_allowance)
    assert all(c.evidence for c in res.conditions)


def test_not_seoul_is_ineligible_and_sorted_first(youth_allowance):
    res = run(youth_allowance, residence_sido="41")
    assert res.status == "ineligible"
    assert res.conditions[0].id == "c1"
    assert res.conditions[0].how_to_check


@pytest.mark.parametrize(
    "birth, expected",
    [
        ("1991-05-01", R.MET),  # 하한 경계
        ("1991-04-30", R.UNMET),  # 하한 하루 전
        ("2007-05-31", R.MET),  # 상한 경계
        ("2007-06-01", R.UNMET),  # 상한 하루 뒤
    ],
)
def test_age_boundaries(youth_allowance, birth, expected):
    assert cond(run(youth_allowance, birth_date=birth), "c2").result is expected


@pytest.mark.parametrize(
    "months, birth, expected",
    [
        (11, "1990-05-01", R.MET),
        (11, "1989-05-01", R.UNMET),
        (12, "1989-05-01", R.MET),
        (24, "1988-05-01", R.MET),
        (24, "1988-04-30", R.UNMET),
    ],
)
def test_veteran_age_extension(youth_allowance, months, birth, expected):
    res = run(
        youth_allowance,
        military_status="discharged_mandatory",
        military_service_months=months,
        birth_date=birth,
    )
    assert cond(res, "c2").result is expected


def test_veteran_missing_months_needs_check(youth_allowance):
    res = run(youth_allowance, military_status="discharged_mandatory", birth_date="1989-06-01")
    c2 = cond(res, "c2")
    assert c2.result is R.UNKNOWN
    assert c2.needs == ["military_service_months"]
    assert res.next_question.field == "military_service_months"


@pytest.mark.parametrize(
    "premium, expected",
    [
        (138780, R.MET),  # 기준값 그대로
        (138781, R.UNMET),  # 1원 넘음
        ({"range": [100000, 130000]}, R.MET),  # 구간 전체가 기준 아래
        ({"range": [100000, 150000]}, R.UNKNOWN),  # 구간이 기준선에 걸침 (07 4-2 예)
        ({"range": [150000, 200000]}, R.UNMET),
    ],
)
def test_premium_table_and_bands(youth_allowance, premium, expected):
    res = run(youth_allowance, health_insurance_premium=premium)
    assert cond(res, "c4").result is expected
    if expected is R.UNKNOWN:
        assert cond(res, "c4").needs == ["health_insurance_premium"]
        assert res.next_question.field == "health_insurance_premium"
        assert "10만 원~15만 원" in cond(res, "c4").my_value


def test_regional_uses_other_column(youth_allowance):
    # 지역가입자 1인 기준은 68,641원
    res = run(youth_allowance, health_insurance_type="regional", health_insurance_premium=70000)
    assert cond(res, "c4").result is R.UNMET


def test_dependent_uses_payer_premium(youth_allowance):
    res = run(
        youth_allowance,
        health_insurance_type="dependent",
        household_size=3,
        health_insurance_premium=...,
        health_insurance_payer_premium=250000,
        health_insurance_payer_type="regional",
    )
    assert cond(res, "c4").result is UNMET_IF(250000 > 240352)


def UNMET_IF(flag):
    return R.UNMET if flag else R.MET


def test_dependent_missing_payer_type_asks_for_lookup_key(youth_allowance):
    res = run(
        youth_allowance,
        health_insurance_type="dependent",
        health_insurance_premium=...,
        health_insurance_payer_premium=200000,
    )
    c4 = cond(res, "c4")
    assert c4.result is R.UNKNOWN
    assert c4.needs == ["health_insurance_payer_type"]


def test_missing_household_size_needs_lookup_key(youth_allowance):
    res = run(youth_allowance, household_size=...)
    assert cond(res, "c4").needs == ["household_size"]


@pytest.mark.parametrize(
    "extra, expected",
    [
        ({"employment_insurance": False}, R.MET),
        ({"employment_insurance": True, "weekly_work_hours": 30}, R.MET),
        ({"employment_insurance": True, "weekly_work_hours": 40, "contract_months": 3}, R.MET),
        ({"employment_insurance": True, "weekly_work_hours": 40, "contract_months": 12}, R.UNMET),
        ({"employment_insurance": True}, R.UNKNOWN),
    ],
)
def test_short_term_work(youth_allowance, extra, expected):
    assert cond(run(youth_allowance, **extra), "c5").result is expected


def test_short_term_unknown_asks_one_of_two_fields(youth_allowance):
    res = run(youth_allowance, employment_insurance=True)
    # any 안에서는 가장 적은 질문으로 풀리는 자식의 needs (07 4-5)
    assert cond(res, "c5").needs in (["weekly_work_hours"], ["contract_months"])


@pytest.mark.parametrize(
    "extra, cid",
    [
        ({"basic_livelihood": True}, "c6"),
        ({"participating_policies": ["policy:서울_청년월세"]}, "c7"),
        ({"past_policies": ["policy:서울_청년수당"]}, "c8"),
        ({"unemployment_benefit": True}, "c9"),
        ({"military_status": "serving"}, "c10"),
        ({"education_status": "enrolled", "school_type": "night"}, "c3"),
    ],
)
def test_exclusions(youth_allowance, extra, cid):
    res = run(youth_allowance, **extra)
    assert res.status == "ineligible"
    assert cond(res, cid).result is R.UNMET


def test_cyber_university_student_allowed(youth_allowance):
    res = run(youth_allowance, education_status="enrolled", school_type="cyber")
    assert cond(res, "c3").result is R.MET


def test_empty_profile_needs_check_and_asks_something(youth_allowance):
    res = judge(youth_allowance, {}, TODAY)
    assert res.status == "needs_check"
    assert res.next_question is not None
    assert res.next_question.can_make_ineligible


def test_unknown_by_user_is_not_asked_again(youth_allowance):
    res = run(youth_allowance, health_insurance_premium="unknown_by_user")
    c4 = cond(res, "c4")
    assert c4.result is R.UNKNOWN
    assert "모르겠어요" in c4.my_value
    assert res.next_question is None or res.next_question.field != "health_insurance_premium"


def test_self_confirmed_shown(youth_allowance):
    data = {**BASE}
    p = profile_from_plain(data)
    p["health_insurance_premium"] = ProfileValue(value=120000, source=Source.SELF_CONFIRMED)
    res = judge(youth_allowance, p, TODAY)
    assert "직접 확인함" in cond(res, "c4").my_value


def test_documents_and_selection_hint(youth_allowance):
    res = run(youth_allowance, employment_insurance=True, weekly_work_hours=20, median_income_pct=70)
    labels = [d["label"] for d in res.documents]
    assert "근로계약서 (단기 근로자만)" in labels
    assert not any("병적증명서" in x for x in labels)
    assert res.selection_hints and res.selection_hints[0]["reason"] == "중위소득 80% 이하 단기 근로"


def test_not_reviewed_is_not_judged(youth_allowance):
    res = judge(youth_allowance, profile_from_plain(BASE), TODAY, notice_state="not_reviewed")
    assert res.status == "not_judged" and res.conditions == []


def test_estimated_margin():
    cs = ConditionSet.model_validate(
        {
            "condition_set_id": "cs",
            "notice_version_id": "nv",
            "policy_id": "p",
            "field_dictionary_version": 1,
            "reference_date": {"type": "fixed", "value": "2026-01-01"},
            "root": {"id": "c", "field": "median_income_pct", "op": "lte", "value": 150},
        }
    )
    est = lambda v: {"median_income_pct": ProfileValue(value=v, source=Source.ESTIMATED)}  # noqa: E731
    assert judge(cs, est(135), date(2026, 1, 1)).status == "eligible"  # 07 4-3 예
    assert judge(cs, est(145), date(2026, 1, 1)).status == "needs_check"
    assert judge(cs, est(160), date(2026, 1, 1)).status == "needs_check"  # 차이 10%p는 아직 확인 필요
    assert judge(cs, est(161), date(2026, 1, 1)).status == "ineligible"


def test_schema_rejects_unknown_field():
    with pytest.raises(ValueError, match="필드 사전에 없는"):
        ConditionSet.model_validate(
            {
                "condition_set_id": "cs",
                "notice_version_id": "nv",
                "policy_id": "p",
                "field_dictionary_version": 1,
                "reference_date": {"type": "fixed", "value": "2026-01-01"},
                "root": {"field": "favorite_color", "op": "eq", "value": "blue"},
            }
        )
