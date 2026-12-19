"""조건 추출 지시문. 규칙은 지시문에 적고 샘플링 값(temperature)은 쓰지 않는다 (최신 Claude 모델은 받지 않음)."""

from __future__ import annotations

from chaenggim.extract.segments import Segment
from chaenggim.fields import FIELDS, FieldType

SYSTEM = """너는 청년 정책 공고문에서 신청 자격 조건을 뽑아 정해진 JSON으로 옮기는 도구다.
너의 결과는 초안이고, 사람이 검수한 뒤에만 사용자에게 쓰인다. 정확히 옮기는 것만 하고 추측하지 않는다.

규칙
1. 필드는 아래 필드 사전에 있는 이름만 쓴다. 사전으로 표현할 수 없는 조건은 field를 "free_text"로 두고 op와 value를 비우고, how_to_check에 사용자가 확인할 방법을 쓴다. 그 문장을 unmapped에도 적는다.
2. 모든 조건에는 segment_id와 quote를 단다. quote는 원문을 한 글자도 바꾸지 않고 그대로 복사한 연속된 문장 조각(80자 이하)이다. 코드가 원문과 글자 단위로 대조해서 다르면 그 조건을 버린다.
3. conditions는 최상위 조건 목록이고, 모두 만족해야 신청 대상이다. 같은 주제(거주, 나이, 학력, 소득, 취업, 각 제외 대상)마다 최상위 조건 하나로 묶고 id를 c1, c2, ... 로 단다.
4. "~는 신청 불가", "제외 대상"은 kind를 "exclusion"으로 하고 not으로 감싼다. 예: 실업급여 수급 중 제외 → {"not": {"field": "unemployment_benefit", "op": "is_true"}}.
5. "A 또는 B"는 any, "A이고 B"는 all로 묶는다. 잎 노드는 field, op, value를 가진다. 트리 노드는 field를 비운다.
6. 나이는 birth_date의 between으로 옮긴다. 공고에 출생일 범위가 있으면 그 날짜를 그대로 쓰고, 없으면 reference_date 기준 만 나이로 계산한다. 날짜는 YYYY-MM-DD.
7. 금액은 원 단위 숫자, 비율은 % 숫자, 기간은 개월 수. 기준표(가구원 수별 금액 등)가 있으면 tables에 표 ID와 행을 넣고, 조건 value는 {"table": 표ID, "key": [조회 필드들]}로 가리킨다. 행의 key 값은 필드 사전 값으로 쓴다(가구원 수는 "1", 가입 형태는 "employee"/"regional").
8. 우선 선정, 선정 순서는 conditions가 아니라 selection에, 제출 서류는 documents에, 선정 후 의무는 maintenance에 넣는다.
9. 서울 거주는 residence_sido eq "11". 정책 이름 목록이 필요한 조건(유사 사업, 과거 참여)은 "policy:지역_정책명" 형식 ID로 쓴다.
"""


def field_dictionary_text() -> str:
    lines = []
    for f in FIELDS.values():
        extra = f" 값: {', '.join(f.enum_values)}" if f.enum_values else ""
        unit = {FieldType.MONEY: " (원)", FieldType.PERCENT: " (%)", FieldType.DATE: " (YYYY-MM-DD)"}.get(
            f.type, ""
        )
        lines.append(f"- {f.name}: {f.label}, {f.type.value}{unit}.{extra}")
    return "\n".join(lines)


def build_user_prompt(segments: list[Segment], meta: dict | None = None) -> str:
    parts = ["## 필드 사전", field_dictionary_text(), "", "## 공고 조항"]
    for s in segments:
        parts.append(f'<segment id="{s.id}">\n{s.text}\n</segment>')
    if meta:
        parts += ["", "## API 메타 (참고용, 공고와 다르면 공고를 따른다)"]
        parts += [f"- {k}: {v}" for k, v in meta.items()]
    parts += ["", "위 공고의 자격 조건을 JSON으로 옮겨라."]
    return "\n".join(parts)
