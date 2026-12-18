"""판정 카드의 "내 값" 표시 문구. 민감 값은 원값 대신 이 문구만 저장한다 (07 10장)."""

from __future__ import annotations

from chaenggim.fields import FIELDS, FieldType
from chaenggim.judge.profile import ProfileValue, Source

_ENUM_KO = {
    "unemployed": "미취업",
    "short_term": "단기 근로",
    "employed": "취업",
    "self_employed": "자영업",
    "freelancer": "프리랜서",
    "enrolled": "재학",
    "on_leave": "휴학",
    "graduated": "졸업",
    "expected_graduate": "졸업 예정",
    "dropped_out": "중퇴",
    "completed": "수료",
    "employee": "직장가입자",
    "regional": "지역가입자",
    "dependent": "피부양자",
    "monthly_rent": "월세",
    "jeonse": "전세",
    "own": "자가",
    "family": "가족 집",
}
_SIDO = {"11": "서울", "26": "부산", "27": "대구", "28": "인천", "41": "경기"}


def _won(x: float) -> str:
    x = int(x)
    if x >= 10000 and x % 10000 == 0:
        return f"{x // 10000:,}만 원"
    return f"{x:,}원"


def display_value(fname: str, pv: ProfileValue) -> str | None:
    if pv.is_unknown_by_user:
        return "모르겠어요"
    f = FIELDS[fname]
    v = pv.value
    suffix = " (직접 확인함)" if pv.source is Source.SELF_CONFIRMED else ""
    if f.type is FieldType.MONEY:
        if pv.is_range:
            lo, hi = v["range"]
            return f"{f.label} {_won(lo)}~{_won(hi)}{suffix}"
        return f"{f.label} {_won(v)}{suffix}"
    if f.type is FieldType.PERCENT:
        if pv.is_range:
            lo, hi = v["range"]
            s = f"{lo:g}~{hi:g}%"
        else:
            s = f"{float(v):g}%"
        if pv.source is Source.ESTIMATED:
            s = f"약 {s} (소득으로 어림)"
        return f"중위소득 {s}{suffix}"
    if f.type is FieldType.DATE:
        return f"{f.label} {v}" if not f.sensitive else f"{str(v)[:4]}년생"
    if f.type is FieldType.CODE and fname == "residence_sido":
        return _SIDO.get(str(v), str(v))
    if f.type is FieldType.BOOL:
        return f"{f.label} {'예' if v else '아니요'}"
    if f.type is FieldType.ENUM:
        return _ENUM_KO.get(str(v), str(v))
    if f.type is FieldType.POLICY_LIST:
        return f"{f.label} {len(v)}개" if v else f"{f.label} 없음"
    if pv.is_range:
        lo, hi = v["range"]
        return f"{f.label} {lo:g}~{hi:g}"
    return f"{f.label} {v}"
