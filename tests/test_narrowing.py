"""좁혀짐 속성 (07 판단 4): 정보가 늘면 결과는 좁혀질 뿐 뒤집히지 않는다.

무작위 프로필 A를 만들고, A의 빈칸을 채우거나 구간을 그 안의 정확한 값으로 바꾼 B를 만든다.
A에서 충족·미충족이던 조건은 B에서도 같아야 한다.
"""

from datetime import date

from hypothesis import HealthCheck, given, settings
from hypothesis import strategies as st

from chaenggim.judge import R, judge
from chaenggim.judge.profile import ProfileValue, Source

from .conftest import TODAY

POLICIES = ["policy:서울_청년월세", "policy:서울_청년수당", "policy:기타"]

SCALARS = {
    "residence_sido": st.sampled_from(["11", "41"]),
    "birth_date": st.dates(date(1985, 1, 1), date(2009, 12, 31)).map(str),
    "military_status": st.sampled_from(["none", "serving", "discharged_mandatory", "exempt"]),
    "military_service_months": st.integers(0, 36),
    "education_status": st.sampled_from(
        ["enrolled", "on_leave", "graduated", "expected_graduate", "dropped_out", "completed"]
    ),
    "school_type": st.sampled_from(["regular", "night", "cyber", "broadcast", "credit_bank"]),
    "health_insurance_type": st.sampled_from(["employee", "regional", "dependent"]),
    "health_insurance_payer_type": st.sampled_from(["employee", "regional"]),
    "household_size": st.integers(1, 10),
    "employment_insurance": st.booleans(),
    "weekly_work_hours": st.integers(0, 52),
    "contract_months": st.integers(1, 24),
    "basic_livelihood": st.booleans(),
    "near_poverty": st.booleans(),
    "unemployment_benefit": st.booleans(),
    "participating_policies": st.lists(st.sampled_from(POLICIES), max_size=2),
    "past_policies": st.lists(st.sampled_from(POLICIES), max_size=2),
}
MONEY = ["health_insurance_premium", "health_insurance_payer_premium"]


@st.composite
def profile_pair(draw):
    full: dict[str, ProfileValue] = {}
    partial: dict[str, ProfileValue] = {}
    for f, strat in SCALARS.items():
        v = draw(strat)
        full[f] = ProfileValue(value=v)
        if draw(st.booleans()):  # A에서 빠질 수 있음
            partial[f] = full[f]
    for f in MONEY:
        exact = draw(st.integers(0, 800_000))
        full[f] = ProfileValue(value=exact, source=Source.SELF_CONFIRMED)
        mode = draw(st.sampled_from(["missing", "band", "exact"]))
        if mode == "band":
            lo = draw(st.integers(max(0, exact - 100_000), exact))
            hi = draw(st.integers(exact, exact + 100_000))
            partial[f] = ProfileValue(value={"range": [lo, hi]}, source=Source.USER_BAND)
        elif mode == "exact":
            partial[f] = full[f]
    return partial, full


@settings(max_examples=1500, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
@given(pair=profile_pair())
def test_more_information_never_flips(youth_allowance, pair):
    partial, full = pair
    a = judge(youth_allowance, partial, TODAY)
    b = judge(youth_allowance, full, TODAY)
    if a.status != "needs_check":
        assert a.status == b.status
    assert b.status != "needs_check"  # 모든 값이 있으면 확인 필요가 남지 않는다
    bmap = {c.id: c.result for c in b.conditions}
    for c in a.conditions:
        if c.result is not R.UNKNOWN:
            assert bmap[c.id] is c.result, c.id
