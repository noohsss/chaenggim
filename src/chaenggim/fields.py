"""필드 사전 (설계 06 4장).

조건과 프로필이 함께 쓰는 공통 언어다. LLM 추출 결과도 이 목록에 있는 필드만 쓸 수 있다.
"""

from dataclasses import dataclass
from enum import StrEnum

FIELD_DICTIONARY_VERSION = 1


class FieldType(StrEnum):
    DATE = "date"
    CODE = "code"
    ENUM = "enum"
    BOOL = "bool"
    NUMBER = "number"
    MONEY = "money"  # 원 단위 정수, 구간 입력 가능
    PERCENT = "percent"  # % 숫자, 구간 입력 가능
    POLICY_LIST = "policy_list"
    NONE = "none"


@dataclass(frozen=True)
class FieldDef:
    name: str
    type: FieldType
    label: str
    # 답하기 쉬운 정도. 1 칩 선택, 2 숫자·금액 입력, 3 서류 확인 (07 5-1)
    ease: int
    sensitive: bool = False
    enum_values: tuple[str, ...] = ()


_FIELDS = [
    FieldDef("birth_date", FieldType.DATE, "생년월일", 1, sensitive=True),
    FieldDef("residence_sido", FieldType.CODE, "거주 시·도", 1),
    FieldDef("residence_sigungu", FieldType.CODE, "거주 시·군·구", 1),
    FieldDef(
        "employment_status",
        FieldType.ENUM,
        "취업 상태",
        1,
        enum_values=("unemployed", "short_term", "employed", "self_employed", "freelancer"),
    ),
    FieldDef("employment_insurance", FieldType.BOOL, "고용보험 가입", 1),
    FieldDef("weekly_work_hours", FieldType.NUMBER, "주 근로시간", 2),
    FieldDef("contract_months", FieldType.NUMBER, "근로계약 기간(개월)", 2),
    FieldDef(
        "education_status",
        FieldType.ENUM,
        "학적",
        1,
        enum_values=("enrolled", "on_leave", "graduated", "expected_graduate", "dropped_out", "completed"),
    ),
    FieldDef(
        "school_type",
        FieldType.ENUM,
        "학교 종류",
        1,
        enum_values=("regular", "night", "cyber", "broadcast", "credit_bank"),
    ),
    FieldDef("household_size", FieldType.NUMBER, "가구원 수", 1),
    FieldDef(
        "health_insurance_type",
        FieldType.ENUM,
        "건강보험 가입 형태",
        1,
        enum_values=("employee", "regional", "dependent"),
    ),
    FieldDef("health_insurance_premium", FieldType.MONEY, "월 건강보험료", 2, sensitive=True),
    FieldDef("health_insurance_payer_premium", FieldType.MONEY, "부양자 월 건강보험료", 2, sensitive=True),
    FieldDef(
        "health_insurance_payer_type",
        FieldType.ENUM,
        "부양자 건강보험 가입 형태",
        1,
        enum_values=("employee", "regional"),
    ),
    FieldDef("household_monthly_income", FieldType.MONEY, "가구 월 소득", 2, sensitive=True),
    FieldDef("median_income_pct", FieldType.PERCENT, "기준 중위소득 대비", 2, sensitive=True),
    FieldDef("basic_livelihood", FieldType.BOOL, "기초생활수급자", 1, sensitive=True),
    FieldDef("near_poverty", FieldType.BOOL, "차상위계층", 1, sensitive=True),
    FieldDef(
        "military_status",
        FieldType.ENUM,
        "병역",
        1,
        enum_values=("none", "serving", "discharged_mandatory", "discharged_other", "exempt"),
    ),
    FieldDef("military_service_months", FieldType.NUMBER, "복무 개월", 2),
    FieldDef("unemployment_benefit", FieldType.BOOL, "실업급여 수급 중", 1),
    FieldDef("participating_policies", FieldType.POLICY_LIST, "참여 중인 정책", 1),
    FieldDef("past_policies", FieldType.POLICY_LIST, "과거 참여한 정책", 1),
    FieldDef(
        "housing_type",
        FieldType.ENUM,
        "주거 형태",
        1,
        enum_values=("monthly_rent", "jeonse", "own", "family", "dormitory", "other"),
    ),
    FieldDef("homeless", FieldType.BOOL, "무주택", 1),
    FieldDef("free_text", FieldType.NONE, "기타 조건", 3),
]

FIELDS: dict[str, FieldDef] = {f.name: f for f in _FIELDS}


def get_field(name: str) -> FieldDef:
    try:
        return FIELDS[name]
    except KeyError:
        raise KeyError(f"필드 사전에 없는 필드: {name}") from None
