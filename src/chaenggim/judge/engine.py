"""판정 엔진 (설계 07).

judge(조건 세트, 프로필, 오늘) → 판정 결과. DB·네트워크·LLM을 부르지 않는 순수 함수다 (07 판단 1).
3값 논리: met(충족) / unmet(미충족) / unknown(확인 필요) (06 6장).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel

from chaenggim.conditions.schema import ConditionNode, ConditionSet, Evidence, Op, TableRef
from chaenggim.fields import FIELDS, FieldType
from chaenggim.judge.display import display_value
from chaenggim.judge.profile import NONE_ANSWER, Profile, ProfileValue, Source

ENGINE_VERSION = "0.1.0"

# 어림값(estimated) 여유 폭, %p (07 4-3, 기획 06 정책 4-2 제안값)
ESTIMATE_MARGIN_PCT = 10.0


class R(StrEnum):
    MET = "met"
    UNMET = "unmet"
    UNKNOWN = "unknown"


@dataclass
class NodeResult:
    result: R
    needs: list[str] = field(default_factory=list)  # 순서 유지, 중복 없음
    note: str | None = None  # 기준표 누락처럼 사용자 답으로 못 푸는 이유


def _uniq(xs: list[str]) -> list[str]:
    seen: set[str] = set()
    out = []
    for x in xs:
        if x not in seen:
            seen.add(x)
            out.append(x)
    return out


# ---------- 값 변환 ----------


def _to_number(v: Any, ftype: FieldType) -> float | date:
    if ftype is FieldType.DATE:
        if isinstance(v, date):
            return v
        return date.fromisoformat(str(v))
    return float(v)


def _interval(pv: ProfileValue, ftype: FieldType) -> tuple[Any, Any]:
    """프로필 값을 [하한, 상한] 구간으로. 단일 값은 [v, v]."""
    if pv.is_range:
        lo, hi = pv.value["range"]
        lo, hi = _to_number(lo, ftype), _to_number(hi, ftype)
    else:
        lo = hi = _to_number(pv.value, ftype)
    if pv.source is Source.ESTIMATED and isinstance(lo, float) and isinstance(hi, float):
        lo, hi = lo - ESTIMATE_MARGIN_PCT, hi + ESTIMATE_MARGIN_PCT
    return lo, hi


def _cmp_interval(op: Op, lo: Any, hi: Any, t: Any) -> R:
    """구간 [lo, hi]와 기준 t 비교 (07 4-2). 걸치면 확인 필요."""
    if op is Op.LTE:
        return R.MET if hi <= t else R.UNMET if lo > t else R.UNKNOWN
    if op is Op.LT:
        return R.MET if hi < t else R.UNMET if lo >= t else R.UNKNOWN
    if op is Op.GTE:
        return R.MET if lo >= t else R.UNMET if hi < t else R.UNKNOWN
    if op is Op.GT:
        return R.MET if lo > t else R.UNMET if hi <= t else R.UNKNOWN
    if op is Op.EQ:
        if lo == hi == t:
            return R.MET
        return R.UNMET if (t < lo or t > hi) else R.UNKNOWN
    if op is Op.NE:
        r = _cmp_interval(Op.EQ, lo, hi, t)
        return {R.MET: R.UNMET, R.UNMET: R.MET, R.UNKNOWN: R.UNKNOWN}[r]
    raise ValueError(op)


def _cmp_between(lo: Any, hi: Any, a: Any, b: Any) -> R:
    if lo >= a and hi <= b:
        return R.MET
    if hi < a or lo > b:
        return R.UNMET
    return R.UNKNOWN


# ---------- 잎 계산 ----------


@dataclass
class Ctx:
    cs: ConditionSet
    profile: Profile
    today: date


def _resolve_threshold(value: Any, ctx: Ctx) -> tuple[Any, NodeResult | None]:
    """기준값이 기준표를 가리키면 프로필의 조회 키로 찾는다 (07 4-4)."""
    if isinstance(value, dict) and "table" in value:
        ref = TableRef.model_validate(value)
        missing = [
            k
            for k in ref.key
            if k not in ctx.profile or ctx.profile[k].is_range or ctx.profile[k].is_unknown_by_user
        ]
        if missing:
            return None, NodeResult(R.UNKNOWN, needs=missing)
        table = ctx.cs.tables.get(ref.table)
        key = "|".join(str(ctx.profile[k].value) for k in ref.key)
        if table is None or key not in table:
            return None, NodeResult(R.UNKNOWN, note=f"기준표 {ref.table}에 {key} 없음")
        return table[key], None
    return value, None


def eval_leaf(node: ConditionNode, ctx: Ctx) -> NodeResult:
    fname = node.field
    assert fname is not None
    if fname == "free_text":
        return NodeResult(R.UNKNOWN, note="free_text")
    fdef = FIELDS[fname]
    pv = ctx.profile.get(fname)

    op = node.op
    assert op is not None

    if pv is None or pv.value is None or pv.is_unknown_by_user:
        return NodeResult(R.UNKNOWN, needs=[fname])

    if op is Op.EXISTS:
        return NodeResult(R.UNMET if pv.value == NONE_ANSWER else R.MET)

    if op in (Op.IS_TRUE, Op.IS_FALSE):
        want = op is Op.IS_TRUE
        return NodeResult(R.MET if bool(pv.value) == want else R.UNMET)

    if op is Op.INTERSECTS:
        mine = set(pv.value or [])
        return NodeResult(R.MET if mine & set(node.value) else R.UNMET)

    if op in (Op.IN, Op.NOT_IN):
        if pv.is_range:
            return NodeResult(R.UNKNOWN, needs=[fname])
        hit = pv.value in node.value
        return NodeResult(R.MET if hit == (op is Op.IN) else R.UNMET)

    # 비교 연산
    if fdef.type in (FieldType.CODE, FieldType.ENUM, FieldType.BOOL) and op in (Op.EQ, Op.NE):
        if pv.is_range:
            return NodeResult(R.UNKNOWN, needs=[fname])
        same = pv.value == node.value
        return NodeResult(R.MET if same == (op is Op.EQ) else R.UNMET)

    lo, hi = _interval(pv, fdef.type)
    if op is Op.BETWEEN:
        a, early = _resolve_threshold(node.value[0], ctx)
        if early:
            return early
        b, early = _resolve_threshold(node.value[1], ctx)
        if early:
            return early
        r = _cmp_between(lo, hi, _to_number(a, fdef.type), _to_number(b, fdef.type))
    else:
        t, early = _resolve_threshold(node.value, ctx)
        if early:
            return early
        r = _cmp_interval(op, lo, hi, _to_number(t, fdef.type))
    # 걸쳐서 확인 필요면 그 필드의 정확한 값이 필요하다
    return NodeResult(r, needs=[fname] if r is R.UNKNOWN else [])


# ---------- 트리 결합 (06 6장) ----------


def eval_node(node: ConditionNode, ctx: Ctx) -> NodeResult:
    if node.is_leaf:
        return eval_leaf(node, ctx)
    if node.not_ is not None:
        c = eval_node(node.not_, ctx)
        flip = {R.MET: R.UNMET, R.UNMET: R.MET, R.UNKNOWN: R.UNKNOWN}
        return NodeResult(flip[c.result], needs=c.needs if c.result is R.UNKNOWN else [], note=c.note)
    kids = [eval_node(c, ctx) for c in node.children()]
    if node.all_ is not None:
        if any(k.result is R.UNMET for k in kids):
            return NodeResult(R.UNMET)
        unknown = [k for k in kids if k.result is R.UNKNOWN]
        if not unknown:
            return NodeResult(R.MET)
        return NodeResult(
            R.UNKNOWN,
            needs=_uniq([n for k in unknown for n in k.needs]),
            note=next((k.note for k in unknown if k.note), None),
        )
    # any
    if any(k.result is R.MET for k in kids):
        return NodeResult(R.MET)
    unknown = [k for k in kids if k.result is R.UNKNOWN]
    if not unknown:
        return NodeResult(R.UNMET)
    # 가장 적은 질문으로 풀리는 자식 (07 4-5). 질문으로 못 푸는 자식(needs 없음)은 뒤로.
    best = min(unknown, key=lambda k: (len(k.needs) == 0, len(k.needs)))
    return NodeResult(R.UNKNOWN, needs=list(best.needs), note=best.note)


# ---------- 결과 ----------

Status = Literal["eligible", "needs_check", "ineligible", "not_judged"]
NoticeState = Literal["normal", "not_reviewed", "changing", "closed"]


class ConditionResult(BaseModel):
    id: str | None
    kind: str | None
    label: str | None
    result: R
    my_value: str | None = None
    needs: list[str] = []
    how_to_check: str | None = None
    evidence: list[Evidence] = []


class NextQuestion(BaseModel):
    field: str
    resolves: list[str]
    can_make_ineligible: bool


class JudgeResult(BaseModel):
    policy_id: str
    condition_set_id: str
    status: Status
    notice_state: NoticeState
    conditions: list[ConditionResult]
    next_question: NextQuestion | None
    selection_hints: list[dict]
    documents: list[dict]
    computed_at: datetime | None = None
    engine_version: str = ENGINE_VERSION


_STATUS = {R.MET: "eligible", R.UNKNOWN: "needs_check", R.UNMET: "ineligible"}


def _my_value(node: ConditionNode, profile: Profile) -> str | None:
    parts = []
    for leaf in node.iter_leaves():
        f = leaf.field
        if f and f in profile and f != "free_text":
            s = display_value(f, profile[f])
            if s and s not in parts:
                parts.append(s)
    return ", ".join(parts) or None


def _candidate_values(fname: str, cs: ConditionSet) -> list[ProfileValue]:
    """다음 질문 고르기용: 그 필드에 넣어 볼 대표값 (기준값 주변)."""
    fdef = FIELDS[fname]
    vals: list[Any] = []
    leaves = [lf for lf in cs.root.iter_leaves() if lf.field == fname]
    if fdef.type is FieldType.BOOL:
        vals = [True, False]
    elif fdef.type is FieldType.ENUM:
        vals = list(fdef.enum_values)
    elif fdef.type is FieldType.POLICY_LIST:
        vals = [[]] + [[p] for lf in leaves for p in (lf.value or [])]
    else:
        raw: list[Any] = []
        for lf in leaves:
            v = lf.value
            raw.extend(v if isinstance(v, list) else [v])
        for lf in leaves:
            if lf.op in (Op.IN, Op.NOT_IN):
                raw.extend(lf.value)
        for t in raw:
            if isinstance(t, dict) and "table" in t:
                tbl = cs.tables.get(t["table"], {})
                ts = list(tbl.values())
            else:
                ts = [t]
            for x in ts:
                if fdef.type is FieldType.DATE:
                    d = date.fromisoformat(str(x))
                    vals += [d - timedelta(days=1), d, d + timedelta(days=1)]
                elif fdef.type is FieldType.CODE:
                    vals += [x, "__other__"]
                else:
                    vals += [float(x) - 1, float(x), float(x) + 1]
    return [ProfileValue(value=v, source=Source.USER) for v in vals]


def _pick_next_question(
    cs: ConditionSet, profile: Profile, results: list[ConditionResult], today: date
) -> NextQuestion | None:
    """07 5-1: 미충족으로 바뀔 수 있는 질문 → 더 많이 푸는 질문 → 답하기 쉬운 질문."""
    resolves: dict[str, list[str]] = {}
    for cr in results:
        if cr.result is R.UNKNOWN:
            for f in cr.needs:
                if profile.get(f) is not None and profile[f].is_unknown_by_user:
                    continue  # "모르겠어요"는 바로 다시 묻지 않는다 (07 3장)
                resolves.setdefault(f, []).append(cr.id or "")
    if not resolves:
        return None

    def can_flip(f: str) -> bool:
        for cand in _candidate_values(f, cs):
            trial = dict(profile)
            trial[f] = cand
            if eval_node(cs.root, Ctx(cs, trial, today)).result is R.UNMET:
                return True
        return False

    scored = []
    for order, (f, ids) in enumerate(resolves.items()):
        flip = can_flip(f)
        scored.append(((not flip, -len(ids), FIELDS[f].ease, order), f, ids, flip))
    scored.sort(key=lambda x: x[0])
    _, f, ids, flip = scored[0]
    return NextQuestion(field=f, resolves=ids, can_make_ineligible=flip)


def judge(
    cs: ConditionSet,
    profile: Profile,
    today: date,
    *,
    notice_state: NoticeState = "normal",
    now: datetime | None = None,
) -> JudgeResult:
    if notice_state in ("not_reviewed", "closed"):
        return JudgeResult(
            policy_id=cs.policy_id,
            condition_set_id=cs.condition_set_id,
            status="not_judged",
            notice_state=notice_state,
            conditions=[],
            next_question=None,
            selection_hints=[],
            documents=[],
            computed_at=now,
        )
    ctx = Ctx(cs, profile, today)
    root = eval_node(cs.root, ctx)

    results: list[ConditionResult] = []
    for node in cs.top_conditions():
        nr = eval_node(node, ctx)
        results.append(
            ConditionResult(
                id=node.id,
                kind=node.kind,
                label=node.label,
                result=nr.result,
                my_value=_my_value(node, profile),
                needs=nr.needs if nr.result is R.UNKNOWN else [],
                how_to_check=node.how_to_check if nr.result is not R.MET else None,
                evidence=node.all_evidence(),
            )
        )

    # 카드 정렬 (07 5장): 대상 아님이면 미충족을, 확인 필요면 확인 필요를 위로
    first = {R.UNMET: R.UNMET, R.UNKNOWN: R.UNKNOWN, R.MET: None}[root.result]
    if first is not None:
        results.sort(key=lambda c: c.result is not first)

    hints = []
    for h in cs.selection:
        if h.when is not None and eval_node(h.when, ctx).result is R.MET:
            hints.append(
                {"label": h.label, "reason": h.reason, "evidence": [e.model_dump() for e in h.evidence]}
            )
    docs = []
    for d in cs.documents:
        applies = R.MET if d.when is None else eval_node(d.when, ctx).result
        if applies is not R.UNMET:
            docs.append(
                {"label": d.label, "applies": applies.value, "evidence": [e.model_dump() for e in d.evidence]}
            )

    nq = None
    if root.result is R.UNKNOWN:
        nq = _pick_next_question(cs, profile, results, today)

    return JudgeResult(
        policy_id=cs.policy_id,
        condition_set_id=cs.condition_set_id,
        status=_STATUS[root.result],
        notice_state=notice_state,
        conditions=results,
        next_question=nq,
        selection_hints=hints,
        documents=docs,
        computed_at=now,
    )
