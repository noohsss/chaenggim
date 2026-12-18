"""프로필 값 모델 (설계 07 3장): 값 + 출처 + 시점."""

from __future__ import annotations

from datetime import datetime
from enum import StrEnum
from typing import Any

from pydantic import BaseModel

UNKNOWN_BY_USER = "unknown_by_user"  # 사용자가 "모르겠어요"라고 답함
NONE_ANSWER = "none"  # exists 조건에 "없음"으로 답함


class Source(StrEnum):
    USER = "user"
    USER_BAND = "user_band"
    SELF_CONFIRMED = "self_confirmed"
    EXTRACTED = "extracted"
    DERIVED = "derived"
    ESTIMATED = "estimated"


class ProfileValue(BaseModel):
    """value 모양: 단일 값, {"range": [하한, 상한]}, 목록, "unknown_by_user"."""

    value: Any
    source: Source = Source.USER
    updated_at: datetime | None = None

    @property
    def is_range(self) -> bool:
        return isinstance(self.value, dict) and "range" in self.value

    @property
    def is_unknown_by_user(self) -> bool:
        return self.value == UNKNOWN_BY_USER


Profile = dict[str, ProfileValue]


def profile_from_plain(data: dict[str, Any], source: Source = Source.USER) -> Profile:
    """테스트·체험 판정용: {"field": 값} → Profile. 구간 값은 user_band로."""
    out: Profile = {}
    for k, v in data.items():
        if isinstance(v, ProfileValue):
            out[k] = v
        elif isinstance(v, dict) and "range" in v:
            out[k] = ProfileValue(value=v, source=Source.USER_BAND)
        else:
            out[k] = ProfileValue(value=v, source=source)
    return out
