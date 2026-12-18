"""서울 청년수당 2026 추가모집 공고의 정답 조건 세트(사람이 작성).

판정 엔진 테스트 픽스처이자 조건 추출 평가의 정답으로 쓴다. 인용은 공고 텍스트에 그대로 있어야 한다.
실행: python tests/fixtures/build_youth_allowance.py
"""

import json
from pathlib import Path

HERE = Path(__file__).parent
TEXT = (HERE / "youth_allowance_2026_2.txt").read_text()
SEG = "sg_youth_allowance_2026_2"


def ev(quote: str) -> list[dict]:
    assert quote in TEXT, quote
    return [{"segment_id": SEG, "quote": quote}]


def leaf(field, op, value=None, **kw):
    d = {"field": field, "op": op}
    if value is not None:
        d["value"] = value
    d.update(kw)
    return d


PREMIUM = {  # 가구원 수: (직장, 지역)
    1: (138780, 68641),
    2: (229357, 164508),
    3: (290169, 240352),
    4: (360410, 322443),
    5: (410439, 378691),
    6: (490306, 473662),
    7: (535512, 525833),
    8: (584741, 579249),
    9: (634423, 628429),
    10: (712921, 697282),
}
table = {}
for n, (emp, reg) in PREMIUM.items():
    table[f"{n}|employee"] = emp
    table[f"{n}|regional"] = reg

TBL = "tbl_youth_allowance_2026_2_premium150"
SIMILAR = ["policy:서울_청년월세", "policy:서울_희망두배", "policy:국민취업지원제도"]

cs = {
    "condition_set_id": "cs_youth_allowance_2026_2_gold",
    "notice_version_id": "nv_youth_allowance_2026_2",
    "policy_id": "policy:서울_청년수당",
    "field_dictionary_version": 1,
    "reference_date": {"type": "application_end", "value": "2026-05-29"},
    "tables": {TBL: table},
    "root": {
        "all": [
            {
                "id": "c1",
                "kind": "eligibility",
                "label": "서울 거주",
                **leaf("residence_sido", "eq", "11", basis="주민등록"),
                "how_to_check": "주민등록상 주소가 서울인지 확인해 주세요",
                "evidence": ev("신청일 기준, 주민등록상 서울시 거주자"),
            },
            {
                "id": "c2",
                "kind": "eligibility",
                "label": "나이 (만 19~34세, 제대군인 최대 37세)",
                "how_to_check": "생년월일과 병역 사항을 확인해 주세요",
                "any": [
                    {
                        "id": "c2a",
                        **leaf("birth_date", "between", ["1991-05-01", "2007-05-31"]),
                        "evidence": ev("만 19세 ~ 만 34세 (1991. 5. 1. ~ 2007. 5. 31. 출생자)"),
                    },
                    {
                        "id": "c2b",
                        "label": "의무복무 1년 미만",
                        "all": [
                            leaf("military_status", "eq", "discharged_mandatory"),
                            leaf("military_service_months", "lt", 12),
                            leaf("birth_date", "between", ["1990-05-01", "2007-05-31"]),
                        ],
                        "evidence": ev("1년 미만 복무 만 35세까지 1990. 5. 1. ~ 2007. 5. 31. 출생"),
                    },
                    {
                        "id": "c2c",
                        "label": "의무복무 1년 이상 2년 미만",
                        "all": [
                            leaf("military_status", "eq", "discharged_mandatory"),
                            leaf("military_service_months", "gte", 12),
                            leaf("military_service_months", "lt", 24),
                            leaf("birth_date", "between", ["1989-05-01", "2007-05-31"]),
                        ],
                        "evidence": ev(
                            "1년 이상 ~ 2년 미만 복무 만 36세까지 1989. 5. 1. ~ 2007. 5. 31. 출생"
                        ),
                    },
                    {
                        "id": "c2d",
                        "label": "의무복무 2년 이상",
                        "all": [
                            leaf("military_status", "eq", "discharged_mandatory"),
                            leaf("military_service_months", "gte", 24),
                            leaf("birth_date", "between", ["1988-05-01", "2007-05-31"]),
                        ],
                        "evidence": ev("2년 이상 복무 만 37세까지 1988. 5. 1. ~ 2007. 5. 31. 출생"),
                    },
                ],
            },
            {
                "id": "c3",
                "kind": "eligibility",
                "label": "최종 학력 졸업 (재학·휴학생 제외)",
                "how_to_check": "졸업(수료·중퇴) 여부와 지금 다니는 학교 종류를 확인해 주세요",
                "any": [
                    {
                        "id": "c3a",
                        **leaf(
                            "education_status",
                            "in",
                            ["graduated", "expected_graduate", "dropped_out", "completed"],
                        ),
                        "evidence": ev(
                            "최종 학력 졸업자(중퇴․제적․수료) 또는 졸업예정자(졸업요건 학점 이수 완료)"
                        ),
                    },
                    {
                        "id": "c3b",
                        "label": "방송통신대·사이버대·학점은행제 재학",
                        "all": [
                            leaf("education_status", "in", ["enrolled", "on_leave"]),
                            leaf("school_type", "in", ["broadcast", "cyber", "credit_bank"]),
                        ],
                        "evidence": ev(
                            "방송통신대학·사이버대학·학점은행제 재학생은 이전 최종 학력 졸업 증빙하여 신청 가능"
                        ),
                    },
                ],
            },
            {
                "id": "c4",
                "kind": "eligibility",
                "label": "중위소득 150% 이하 (건강보험료 기준)",
                "how_to_check": "건강보험 앱의 납부 내역에서 4월 본인부담금(노인장기요양보험료 제외)을 확인해 주세요",
                "evidence": ev("2026년 4월 기준 중위소득 150% 이하(건강보험료 월 부과액 기준)"),
                "any": [
                    {
                        "id": "c4a",
                        "label": "본인이 가입자",
                        "all": [
                            leaf("health_insurance_type", "in", ["employee", "regional"]),
                            leaf(
                                "health_insurance_premium",
                                "lte",
                                {"table": TBL, "key": ["household_size", "health_insurance_type"]},
                            ),
                        ],
                    },
                    {
                        "id": "c4b",
                        "label": "피부양자·세대원 (부양자 부과액 기준)",
                        "all": [
                            leaf("health_insurance_type", "eq", "dependent"),
                            leaf(
                                "health_insurance_payer_premium",
                                "lte",
                                {"table": TBL, "key": ["household_size", "health_insurance_payer_type"]},
                            ),
                        ],
                        "evidence": ev("보험료를\n납부하는 부양자(가입자, 세대주)의 부과액을 기준으로 함"),
                    },
                ],
            },
            {
                "id": "c5",
                "kind": "eligibility",
                "label": "미취업 또는 단기 근로",
                "how_to_check": "고용보험 가입 여부와 근로계약서의 주 근로시간·계약 기간을 확인해 주세요",
                "evidence": ev("미취업 청년 및 단기 근로 청년 신청 가능"),
                "any": [
                    {
                        "id": "c5a",
                        **leaf("employment_insurance", "is_false"),
                        "evidence": ev("미취업 청년 : 고용보험 미가입 상태인 청년"),
                    },
                    {
                        "id": "c5b",
                        "all": [
                            leaf("employment_insurance", "is_true"),
                            {
                                "any": [
                                    leaf("weekly_work_hours", "lte", 30),
                                    leaf("contract_months", "lte", 3),
                                ]
                            },
                        ],
                        "evidence": ev("주 30시간 이하 또는 3개월 이하 근로계약을 체결한 고용"),
                    },
                ],
            },
            {
                "id": "c6",
                "kind": "exclusion",
                "label": "기초생활수급자·차상위계층 아님",
                "not": {"any": [leaf("basic_livelihood", "is_true"), leaf("near_poverty", "is_true")]},
                "evidence": ev("기초생활수급자(생계·의료·주거·교육 급여자) 및 차상위계층은 신청 불가"),
            },
            {
                "id": "c7",
                "kind": "exclusion",
                "label": "유사 사업 참여 중 아님",
                "not": leaf("participating_policies", "intersects", SIMILAR),
                "evidence": ev("유사 사업에 참여 중인 자 (2026년 5월 1일부터 사업 참여 종료일까지)"),
            },
            {
                "id": "c8",
                "kind": "exclusion",
                "label": "과거 청년수당 참여자 아님 (생애 1회)",
                "not": leaf("past_policies", "intersects", ["policy:서울_청년수당"]),
                "evidence": ev("2017 ~ 2026년 1차 서울 청년수당 사업참여자 (생애 1회 지원)"),
            },
            {
                "id": "c9",
                "kind": "exclusion",
                "label": "실업급여 수급 중 아님",
                "not": leaf("unemployment_benefit", "is_true"),
                "evidence": ev("실업급여 수급 중인 자 (청년수당 신청 시점부터 사업 참여 종료일까지)"),
            },
            {
                "id": "c10",
                "kind": "exclusion",
                "label": "군 복무 중 아님",
                "not": leaf("military_status", "eq", "serving"),
                "evidence": ev("군 복무 중인 자(사회복무요원 포함)"),
            },
        ]
    },
    "selection": [
        {
            "label": "우선 선정 대상일 수 있어요",
            "reason": "중위소득 80% 이하 단기 근로",
            "when": {"all": [leaf("employment_insurance", "is_true"), leaf("median_income_pct", "lte", 80)]},
            "evidence": ev("중위소득 80% 이하 단기 근로 청년"),
        },
    ],
    "documents": [
        {
            "label": "최종학교 졸업증명서 또는 수료증",
            "evidence": ev("최종학교(중·고·대학·대학원) 졸업증명서 또는 수료증 필수 제출"),
        },
        {
            "label": "근로계약서 (단기 근로자만)",
            "when": leaf("employment_insurance", "is_true"),
            "evidence": ev("(단기근로자*만 제출) 근로계약서"),
        },
        {
            "label": "병적증명서 또는 주민등록초본 (만 35~37세 의무복무 제대군인만)",
            "when": {
                "all": [
                    leaf("military_status", "eq", "discharged_mandatory"),
                    leaf("birth_date", "lt", "1991-05-01"),
                ]
            },
            "evidence": ev("(만 35세~37세인 의무복무 제대군인만 제출) 병적증명서 또는 주민등록초본"),
        },
    ],
    "maintenance": [
        {"label": "매월 자기성장기록서 제출", "evidence": ev("‘자기성장기록서’ 매월 작성·제출")},
        {
            "label": "취업·전출·입대 시 자격상실 신고",
            "evidence": ev("취업, 서울 외 거주, 입대 등의 사유로 자격상실 사유 발생 시 즉시 신고"),
        },
    ],
}

(HERE / "youth_allowance_2026_2.gold.json").write_text(json.dumps(cs, ensure_ascii=False, indent=1))
print("ok")
