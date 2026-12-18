"""추출 결과를 정답 조건 세트와 비교한다 (06 평가 세트).

두 가지를 본다.
1. 잎 조건 일치: (필드, 연산, 값)이 같은 잎의 정밀도·재현율.
2. 판정 일치: 무작위 프로필 N개를 두 조건 세트로 판정해 종합 결과가 같은 비율.
   잎 표현이 달라도 뜻이 같으면 판정이 같으므로, 사용자에게 실제로 중요한 지표는 2번이다.
"""

from __future__ import annotations

import random
from dataclasses import dataclass
from datetime import date, timedelta

from chaenggim.conditions.schema import ConditionSet
from chaenggim.extract.verify import leaf_signatures
from chaenggim.fields import FIELDS, FieldType
from chaenggim.judge import judge
from chaenggim.judge.profile import ProfileValue


@dataclass
class EvalResult:
    leaf_precision: float
    leaf_recall: float
    judge_agreement: float
    disagreements: list[dict]


def _random_profile(rng: random.Random, gold: ConditionSet) -> dict[str, ProfileValue]:
    """정답 세트의 기준값 주변에서 값을 뽑아 경계가 자주 나오게 한다."""
    anchors: dict[str, list] = {}
    for lf in gold.root.iter_leaves():
        if lf.field is None:
            continue
        v = lf.value
        vals = v if isinstance(v, list) else [v]
        anchors.setdefault(lf.field, []).extend(x for x in vals if not isinstance(x, dict))
    for t in gold.tables.values():
        anchors.setdefault("health_insurance_premium", []).extend(t.values())
        anchors.setdefault("health_insurance_payer_premium", []).extend(t.values())
    prof: dict[str, ProfileValue] = {}
    for name, f in FIELDS.items():
        if name == "free_text" or rng.random() < 0.1:
            continue
        a = anchors.get(name, [])
        if f.type is FieldType.BOOL:
            v = rng.random() < 0.3
        elif f.type is FieldType.ENUM:
            v = rng.choice(f.enum_values)
        elif f.type is FieldType.CODE:
            v = rng.choice(["11", "11", "41"])
        elif f.type is FieldType.POLICY_LIST:
            pool = [x for x in a if isinstance(x, str)] + ["policy:기타"]
            v = rng.sample(pool, k=rng.randint(0, min(2, len(pool))))
        elif f.type is FieldType.DATE:
            day = date.fromisoformat(rng.choice(a)) if a else date(1999, 1, 1)
            v = (day + timedelta(days=rng.choice([-400, -1, 0, 1, 400]))).isoformat()
        elif name == "household_size":
            v = rng.randint(1, 6)
        else:
            base = float(rng.choice(a)) if a else 50.0
            v = max(0.0, base + rng.choice([-1, 0, 1]) * max(1.0, abs(base) * rng.choice([0, 0.01, 0.2])))
        prof[name] = ProfileValue(value=v)
    return prof


def evaluate(
    candidate: ConditionSet,
    gold: ConditionSet,
    *,
    n_profiles: int = 2000,
    seed: int = 7,
    today: date | None = None,
) -> EvalResult:
    sc, sg = leaf_signatures(candidate.root), leaf_signatures(gold.root)
    tp = len(sc & sg)
    rng = random.Random(seed)
    today = today or date.fromisoformat(gold.reference_date.value)
    same = 0
    dis: list[dict] = []
    for _ in range(n_profiles):
        p = _random_profile(rng, gold)
        a = judge(candidate, p, today).status
        b = judge(gold, p, today).status
        if a == b:
            same += 1
        elif len(dis) < 20:
            dis.append({"candidate": a, "gold": b, "profile": {k: v.value for k, v in p.items()}})
    return EvalResult(
        leaf_precision=tp / len(sc) if sc else 0.0,
        leaf_recall=tp / len(sg) if sg else 0.0,
        judge_agreement=same / n_profiles,
        disagreements=dis,
    )
