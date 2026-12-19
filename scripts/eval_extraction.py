"""실제 Claude(Haiku 5.5)로 조건 추출을 돌리고 정답 조건 세트와 비교한다 (06 평가 세트).

실제 LLM을 부르는 유일한 곳이다. 테스트에서는 부르지 않는다.
예상 비용: 1회 약 입력 1만·출력(생각 포함) 6천 토큰 → 약 $0.004, 기본 2회 약 $0.008.
스키마 오류로 재시도하면 그 회차는 최대 약 2배.

실행:
    uv run python scripts/fetch_fixtures.py      # 공고 원문
    uv run python scripts/eval_extraction.py      # 추출 + 평가
결과 원본(공고 인용 포함)은 eval_out/에 저장하고 저장소에 넣지 않는다.
"""

from __future__ import annotations

import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

from chaenggim.conditions.schema import ConditionSet
from chaenggim.extract.convert import to_condition_set
from chaenggim.extract.evaluate import evaluate
from chaenggim.extract.pipeline import run_extraction
from chaenggim.extract.segments import Segment
from chaenggim.extract.verify import leaf_signatures, verify_condition_set

ROOT = Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
OUT = ROOT / "eval_out"
SEG = "sg_youth_allowance_2026_2"  # 정답 세트가 쓰는 조항 ID (공고 전체를 한 조항으로)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--runs", type=int, default=2)
    args = ap.parse_args()
    if args.runs < 1:
        ap.error("--runs는 1 이상")

    notice = FIX / "youth_allowance_2026_2.txt"
    if not notice.exists():
        print("공고 원문 없음: uv run python scripts/fetch_fixtures.py")
        return 1
    gold = ConditionSet.model_validate_json((FIX / "youth_allowance_2026_2.gold.json").read_text())
    segs = [Segment(id=SEG, heading="전체", text=notice.read_text())]
    seg_text = {SEG: segs[0].text}

    run = run_extraction(
        segs, policy_id=gold.policy_id, notice_version_id=gold.notice_version_id, runs=args.runs
    )

    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    OUT.mkdir(exist_ok=True)
    summary: dict = {"runs": []}
    sg = leaf_signatures(gold.root)
    for i, call in enumerate(run.calls):
        cs, probs = to_condition_set(
            call.output,
            condition_set_id=f"cs_eval_r{i + 1}",
            notice_version_id=gold.notice_version_id,
            policy_id=gold.policy_id,
        )
        verified, report = verify_condition_set(cs, seg_text)
        ev = evaluate(verified, gold)
        sc = leaf_signatures(verified.root)
        r = {
            "run": i + 1,
            "input_tokens": call.input_tokens,
            "output_tokens": call.output_tokens,
            "cost_usd": round(call.cost_usd, 4),
            "seconds": round(call.seconds, 1),
            "leaf_precision": round(ev.leaf_precision, 3),
            "leaf_recall": round(ev.leaf_recall, 3),
            "judge_agreement": round(ev.judge_agreement, 3),
            "convert_problems": probs,
            "verify": report.as_dict(),
            "extra_leaves": sorted(sc - sg),
            "missing_leaves": sorted(sg - sc),
            "disagreements": ev.disagreements[:5],
            "unmapped": call.output.unmapped,
        }
        summary["runs"].append(r)
        (OUT / f"{stamp}-r{i + 1}.raw.json").write_text(call.output.model_dump_json(indent=2, by_alias=True))
        (OUT / f"{stamp}-r{i + 1}.verified.json").write_text(
            verified.model_dump_json(indent=2, by_alias=True)
        )
    summary["run_diff"] = run.report.run_diff
    summary["total_cost_usd"] = round(run.cost_usd, 4)
    (OUT / f"{stamp}-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2, default=str))

    for r in summary["runs"]:
        print(
            f"r{r['run']}: 잎 정밀도 {r['leaf_precision']:.0%}, 재현율 {r['leaf_recall']:.0%}, "
            f"판정 일치 {r['judge_agreement']:.1%}, 버린 조건 {len(r['verify']['dropped'])}개, "
            f"토큰 {r['input_tokens']}/{r['output_tokens']}, ${r['cost_usd']}, {r['seconds']}초"
        )
    print(f"실행 간 차이 {len(run.report.run_diff)}개 ({args.runs}회 실행), 총 ${summary['total_cost_usd']}")
    print(f"자세한 결과: {OUT / (stamp + '-summary.json')}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
