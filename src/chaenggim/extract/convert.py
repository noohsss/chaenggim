"""LLM 출력(ExtractionOutput) → 판정용 ConditionSet."""

from __future__ import annotations

from chaenggim.conditions.schema import ConditionNode, ConditionSet, Hint, ReferenceDate
from chaenggim.extract.llm_schema import ExtractionOutput, LLMHint, LLMNode, LLMTableRef
from chaenggim.fields import FIELD_DICTIONARY_VERSION


def _node(n: LLMNode, problems: list[str]) -> ConditionNode | None:
    d: dict = {
        "id": n.id,
        "kind": n.kind,
        "label": n.label,
        "how_to_check": n.how_to_check,
        "confidence": n.confidence,
    }
    if n.quote and n.segment_id:
        d["evidence"] = [{"segment_id": n.segment_id, "quote": n.quote}]
    if n.field:
        value = n.value.model_dump() if isinstance(n.value, LLMTableRef) else n.value
        d.update(field=n.field, op=n.op if n.field != "free_text" else None, value=value)
        if n.op in ("is_true", "is_false", "exists"):
            d["value"] = None
    elif n.all is not None:
        kids = [k for k in (_node(c, problems) for c in n.all) if k is not None]
        if len(kids) != len(n.all):
            problems.append(f"{n.id or n.label}: all의 자식이 스키마 오류로 빠져 묶음을 버림")
            return None
        d["all"] = kids
    elif n.any is not None:
        kids = [k for k in (_node(c, problems) for c in n.any) if k is not None]
        if not kids:
            return None
        d["any"] = kids
    elif n.not_ is not None:
        child = _node(n.not_, problems)
        if child is None:
            return None
        d["not"] = child
    else:
        problems.append(f"{n.id or n.label}: 빈 노드")
        return None
    try:
        return ConditionNode.model_validate(d)
    except ValueError as e:
        problems.append(f"{n.id or n.label}: {e.errors()[0]['msg'] if hasattr(e, 'errors') else e}")
        return None


def _hint(h: LLMHint, problems: list[str]) -> Hint:
    return Hint(
        label=h.label,
        reason=h.reason,
        when=_node(h.when, problems) if h.when else None,
        evidence=[{"segment_id": h.segment_id, "quote": h.quote}],
    )


def to_condition_set(
    out: ExtractionOutput, *, condition_set_id: str, notice_version_id: str, policy_id: str
) -> tuple[ConditionSet, list[str]]:
    problems: list[str] = []
    tops = [k for k in (_node(c, problems) for c in out.conditions) if k is not None]
    tables = {t.table: {"|".join(r.key): r.value for r in t.rows} for t in out.tables}
    cs = ConditionSet(
        condition_set_id=condition_set_id,
        notice_version_id=notice_version_id,
        policy_id=policy_id,
        field_dictionary_version=FIELD_DICTIONARY_VERSION,
        reference_date=ReferenceDate(type=out.reference_date_type, value=out.reference_date),
        root=ConditionNode.model_validate({"all": tops}) if tops else ConditionNode(field="free_text"),
        selection=[_hint(h, problems) for h in out.selection],
        documents=[_hint(h, problems) for h in out.documents],
        maintenance=[_hint(h, problems) for h in out.maintenance],
        tables=tables,
    )
    return cs, problems
