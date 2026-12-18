"""조항 나누기와 자격 조항 고르기 (06 7장 2단계, 규칙만 씀).

조항 분할은 원래 수집 모듈(01) 몫이다. 여기 것은 수집 모듈이 붙기 전까지 쓰는 간단한 버전이다.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

# 공고문에서 조항이 시작되는 줄: "1. 사업개요", "□ 소득요건", "※ 사업 참여 제외 대상"
_HEADING = re.compile(r"^\s*(\d+\.\s|□|■|※\s*사업\s*참여\s*제외|\[.+\]$)")

KEYWORDS = [
    "자격",
    "대상",
    "요건",
    "제외",
    "연령",
    "나이",
    "소득",
    "거주",
    "신청 불가",
    "불가",
    "선정",
    "서류",
    "우선",
    "만 ",
    "출생",
    "의무",
    "상실",
    "중복",
]


@dataclass
class Segment:
    id: str
    heading: str
    text: str


def split_segments(text: str, prefix: str) -> list[Segment]:
    segs: list[Segment] = []
    buf: list[str] = []

    def flush() -> None:
        if buf and "".join(buf).strip():
            body = "\n".join(buf)
            segs.append(Segment(id=f"{prefix}_{len(segs) + 1:03d}", heading=buf[0].strip()[:40], text=body))

    for line in text.splitlines():
        if _HEADING.match(line) and buf:
            flush()
            buf = []
        buf.append(line)
    flush()
    return segs


def select_eligibility_segments(segs: list[Segment]) -> list[Segment]:
    """키워드가 있는 조항 + 앞뒤 하나씩. 하나도 없으면 전체."""
    hit = {i for i, s in enumerate(segs) if any(k in s.text for k in KEYWORDS)}
    if not hit:
        return segs
    keep = set()
    for i in hit:
        keep |= {i - 1, i, i + 1}
    return [segs[i] for i in sorted(keep) if 0 <= i < len(segs)]
