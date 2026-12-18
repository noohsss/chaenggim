"""테스트용 공고 원문을 원래 게시처에서 받아 텍스트로 만든다.

공고 원문은 저장소에 넣지 않는다. 서울시 공고는 공공누리 제4유형(출처표시, 상업적 이용금지,
변경금지)이라 공개 저장소에 다시 배포하지 않고, 테스트할 때 게시처에서 받는다.
youth.seoul.go.kr의 robots.txt는 첨부 다운로드 경로를 막지 않는다 (docs/design/03 참고).

실행: uv run python scripts/fetch_fixtures.py
"""

from __future__ import annotations

import io
import sys
import urllib.request
from pathlib import Path

import pdfplumber

FIX = Path(__file__).resolve().parent.parent / "tests" / "fixtures"
UA = "chaenggim-fixture-fetcher/0.1 (+https://github.com/noohsss/chaenggim)"

NOTICES = {
    # 2026년 서울 청년수당 참여자 추가(2차) 모집 공고, 서울특별시 공고 제2026-1618호
    "youth_allowance_2026_2.txt": "https://youth.seoul.go.kr/atch/fileDown.do?cnncSn=2605220004&cnncTy=bbs&ordr=1",
}


def main() -> int:
    for name, url in NOTICES.items():
        out = FIX / name
        if out.exists():
            print(f"있음: {out.name}")
            continue
        req = urllib.request.Request(url, headers={"User-Agent": UA})
        with urllib.request.urlopen(req, timeout=30) as r:
            data = r.read()
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            text = "\n".join((p.extract_text() or "") for p in pdf.pages)
        out.write_text(text)
        print(f"받음: {out.name} ({len(text)}자)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
