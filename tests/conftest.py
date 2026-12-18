from datetime import date
from pathlib import Path

import pytest

from chaenggim.conditions import ConditionSet

FIX = Path(__file__).parent / "fixtures"
TODAY = date(2026, 5, 28)


NOTICE_TEXT = FIX / "youth_allowance_2026_2.txt"


@pytest.fixture(scope="session")
def notice_text() -> str:
    """공고 원문 텍스트. 저장소에 없으므로 scripts/fetch_fixtures.py로 받는다."""
    if not NOTICE_TEXT.exists():
        pytest.skip("공고 원문 없음: uv run python scripts/fetch_fixtures.py")
    return NOTICE_TEXT.read_text()


@pytest.fixture(scope="session")
def youth_allowance() -> ConditionSet:
    return ConditionSet.model_validate_json((FIX / "youth_allowance_2026_2.gold.json").read_text())


# 기획 02의 페르소나와 비슷한, 모든 조건을 채운 "신청 대상" 기본 프로필
BASE = {
    "residence_sido": "11",
    "birth_date": "1999-03-15",
    "military_status": "none",
    "education_status": "graduated",
    "health_insurance_type": "employee",
    "household_size": 1,
    "health_insurance_premium": 90000,
    "employment_insurance": False,
    "basic_livelihood": False,
    "near_poverty": False,
    "participating_policies": [],
    "past_policies": [],
    "unemployment_benefit": False,
}
