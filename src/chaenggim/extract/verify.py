"""코드 검증 (06 7-1). LLM 없이 돈다.

- 근거 글자 일치: 인용이 조항 텍스트에 그대로 있어야 한다. 공백·줄바꿈만 정규화한다.
  못 찾으면 그 조건을 버린다 (06 원칙 2).
- 숫자 근거: 조건 값의 숫자가 인용 안에 있는지. 없으면 표시만 한다.
- 2회 실행 비교: 두 결과에서 다르게 나온 조건을 표시한다.
"""

from __future__ import annotations

import json
import re
from dataclasses import dataclass, field
from typing import Any

from chaenggim.conditions.schema import ConditionNode, ConditionSet, Evidence

_WS = re.compile(r"\s+")


def _normalize_with_map(text: str) -> tuple[str, list[int]]:
    """공백 묶음을 공백 하나로. 정규화 글자 → 원문 위치 표."""
    out: list[str] = []
    pos: list[int] = []
    i = 0
    while i < len(text):
        if text[i].isspace():
            j = i
            while j < len(text) and text[j].isspace():
                j += 1
            out.append(" ")
            pos.append(i)
            i = j
        else:
            out.append(text[i])
            pos.append(i)
            i += 1
    return "".join(out), pos


def locate_quote(segment_text: str, quote: str) -> tuple[int, int] | None:
    """인용의 원문 위치 [start, end). 공백 차이만 허용."""
    if not quote or not quote.strip():
        return None
    norm, pos = _normalize_with_map(segment_text)
    q = _WS.sub(" ", quote.strip())
    k = norm.find(q)
    if k < 0:
        return None
    start = pos[k]
    last = pos[k + len(q) - 1]
    return start, last + 1


def _numbers_in(value: Any) -> list[str]:
    if isinstance(value, dict):
        return []  # 기준표 값은 표 검증에서
    if isinstance(value, list):
        return [n for v in value for n in _numbers_in(v)]
    if isinstance(value, bool) or value is None:
        return []
    if isinstance(value, (int, float)):
        v = float(value)
        return [str(int(v)) if v.is_integer() else str(v)]
    m = re.fullmatch(r"(\d{4})-(\d{2})-(\d{2})", str(value))
    if m:
        return [m.group(1)]  # 날짜는 연도만 확인 (표기가 "1991. 5. 1." 등 다양함)
    return []


def _quote_has_number(quote: str, n: str) -> bool:
    digits = quote.replace(",", "")
    return re.search(rf"(?<!\d){re.escape(n)}(?!\d)", digits) is not None


@dataclass
class VerifyReport:
    dropped: list[str] = field(default_factory=list)  # 인용 불일치로 버린 조건
    number_flags: list[str] = field(default_factory=list)  # 숫자 근거 없음
    missing_evidence: list[str] = field(default_factory=list)  # 근거가 하나도 없는 최상위 조건
    run_diff: list[str] = field(default_factory=list)  # 2회 실행에서 다른 조건

    def as_dict(self) -> dict:
        return self.__dict__


def _verify_evidence(evs: list[Evidence], segments: dict[str, str]) -> bool:
    for e in evs:
        text = segments.get(e.segment_id)
        loc = locate_quote(text, e.quote) if text is not None else None
        if loc is None:
            return False
        e.start, e.end = loc
    return True


def _prune(
    node: ConditionNode, segments: dict[str, str], report: VerifyReport, inherited_quotes: list[str]
) -> ConditionNode | None:
    """인용이 틀린 노드를 버린다. 버린 자식 때문에 all/any가 비면 그 노드도 버린다."""
    name = node.id or node.label or node.field or "?"
    if not _verify_evidence(node.evidence, segments):
        report.dropped.append(name)
        return None
    quotes = inherited_quotes + [e.quote for e in node.evidence]
    if node.is_leaf:
        for n in _numbers_in(node.value):
            if not any(_quote_has_number(q, n) for q in quotes):
                report.number_flags.append(f"{name}: {n}")
        return node
    if node.not_ is not None:
        child = _prune(node.not_, segments, report, quotes)
        if child is None:
            report.dropped.append(name)
            return None
        node.not_ = child
        return node
    kids = [k for k in (_prune(c, segments, report, quotes) for c in node.children()) if k is not None]
    if not kids:
        report.dropped.append(name)
        return None
    if node.all_ is not None:
        if len(kids) != len(node.all_):
            # all에서 조건 하나를 빼면 더 느슨해진다 → 이 묶음 전체를 버린다
            report.dropped.append(name)
            return None
        node.all_ = kids
    else:
        node.any_ = kids
    return node


def verify_condition_set(cs: ConditionSet, segments: dict[str, str]) -> tuple[ConditionSet, VerifyReport]:
    report = VerifyReport()
    cs = cs.model_copy(deep=True)
    tops = cs.top_conditions()
    kept = []
    for top in tops:
        n = _prune(top, segments, report, [])
        if n is None:
            continue
        if not n.all_evidence():
            report.missing_evidence.append(n.id or n.label or "?")
        kept.append(n)
    if cs.root.all_ is not None:
        cs.root.all_ = kept
    for hints in (cs.selection, cs.documents, cs.maintenance):
        for h in list(hints):
            if not _verify_evidence(h.evidence, segments):
                report.dropped.append(f"hint:{h.label}")
                hints.remove(h)
    return cs, report


# ---------- 비교 (2회 실행, 정답 세트) ----------


def _canon(v: Any) -> Any:
    """30과 30.0처럼 표기만 다른 값을 같게 본다."""
    if isinstance(v, bool) or v is None:
        return v
    if isinstance(v, float) and v.is_integer():
        return int(v)
    if isinstance(v, list):
        return [_canon(x) for x in v]
    if isinstance(v, dict):
        return {k: _canon(x) for k, x in v.items()}
    return v


def leaf_signatures(node: ConditionNode) -> set[str]:
    out = set()
    for lf in node.iter_leaves():
        out.add(
            json.dumps(
                [lf.field, lf.op.value if lf.op else None, _canon(lf.value)],
                ensure_ascii=False,
                sort_keys=True,
                default=str,
            )
        )
    return out


def compare_runs(a: ConditionSet, b: ConditionSet) -> list[str]:
    """두 실행의 잎 조건 차이. 순서와 ID는 무시한다."""
    sa, sb = leaf_signatures(a.root), leaf_signatures(b.root)
    return sorted([f"1회만: {s}" for s in sa - sb] + [f"2회만: {s}" for s in sb - sa])
