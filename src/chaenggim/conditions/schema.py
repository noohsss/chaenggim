"""조건 JSON 스키마 (설계 06 5장).

조건 세트는 공고 버전 하나에 하나다. 조건은 all / any / not 노드와 비교 잎으로 된 트리다.
"""

from __future__ import annotations

from collections.abc import Iterator
from enum import StrEnum
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from chaenggim.fields import FIELDS


class Op(StrEnum):
    EQ = "eq"
    NE = "ne"
    IN = "in"
    NOT_IN = "not_in"
    LT = "lt"
    LTE = "lte"
    GT = "gt"
    GTE = "gte"
    BETWEEN = "between"
    INTERSECTS = "intersects"
    IS_TRUE = "is_true"
    IS_FALSE = "is_false"
    EXISTS = "exists"


ConditionKind = Literal["eligibility", "exclusion"]


class Evidence(BaseModel):
    """근거 인용. start/end는 LLM이 아니라 코드 검증이 채운다 (06 7-1)."""

    segment_id: str
    quote: str
    start: int | None = None
    end: int | None = None


class TableRef(BaseModel):
    """기준표를 가리키는 값. 예: 공고별 건보료 기준표 (06 4-1)."""

    table: str
    key: list[str]


class ConditionNode(BaseModel):
    model_config = ConfigDict(populate_by_name=True, extra="forbid")

    id: str | None = None
    kind: ConditionKind | None = None
    label: str | None = None
    how_to_check: str | None = None
    evidence: list[Evidence] = Field(default_factory=list)
    confidence: float | None = None  # 저장만 하고 판정에 쓰지 않는다

    # 잎
    field: str | None = None
    op: Op | None = None
    value: Any = None
    basis: str | None = None

    # 트리
    all_: list[ConditionNode] | None = Field(default=None, alias="all")
    any_: list[ConditionNode] | None = Field(default=None, alias="any")
    not_: ConditionNode | None = Field(default=None, alias="not")

    @property
    def is_leaf(self) -> bool:
        return self.field is not None

    @model_validator(mode="after")
    def _one_shape(self) -> ConditionNode:
        shapes = [
            self.field is not None,
            self.all_ is not None,
            self.any_ is not None,
            self.not_ is not None,
        ]
        if sum(shapes) != 1:
            raise ValueError(f"조건 {self.id or '?'}: 잎(field) 또는 all/any/not 중 정확히 하나여야 함")
        if self.field is not None:
            if self.field not in FIELDS:
                raise ValueError(f"조건 {self.id or '?'}: 필드 사전에 없는 필드 {self.field}")
            if self.field == "free_text":
                if self.op is not None:
                    raise ValueError(f"조건 {self.id or '?'}: free_text 잎에는 op를 두지 않음")
            elif self.op is None:
                raise ValueError(f"조건 {self.id or '?'}: 잎에는 op가 필요함")
            if self.op is Op.BETWEEN and not (isinstance(self.value, list) and len(self.value) == 2):
                raise ValueError(f"조건 {self.id or '?'}: between 값은 [하한, 상한]")
        if self.all_ is not None and not self.all_:
            raise ValueError(f"조건 {self.id or '?'}: all이 비어 있음")
        if self.any_ is not None and not self.any_:
            raise ValueError(f"조건 {self.id or '?'}: any가 비어 있음")
        return self

    def children(self) -> list[ConditionNode]:
        if self.all_ is not None:
            return self.all_
        if self.any_ is not None:
            return self.any_
        if self.not_ is not None:
            return [self.not_]
        return []

    def iter_leaves(self) -> Iterator[ConditionNode]:
        if self.is_leaf:
            yield self
        for child in self.children():
            yield from child.iter_leaves()

    def all_evidence(self) -> list[Evidence]:
        """이 노드와 자식의 근거. 트리 노드의 근거는 자식 근거로 대신할 수 있다 (06 5장)."""
        out = list(self.evidence)
        for child in self.children():
            out.extend(child.all_evidence())
        return out


class ReferenceDate(BaseModel):
    type: Literal["application_start", "application_end", "notice_date", "fixed"]
    value: str  # ISO 날짜


class Hint(BaseModel):
    label: str
    reason: str | None = None
    when: ConditionNode | None = None
    evidence: list[Evidence] = Field(default_factory=list)


class ConditionSet(BaseModel):
    condition_set_id: str
    notice_version_id: str
    policy_id: str
    field_dictionary_version: int
    reference_date: ReferenceDate
    root: ConditionNode
    selection: list[Hint] = Field(default_factory=list)
    documents: list[Hint] = Field(default_factory=list)
    maintenance: list[Hint] = Field(default_factory=list)
    # 공고별 기준표: 표 ID → {"키1|키2": 기준값}
    tables: dict[str, dict[str, float]] = Field(default_factory=dict)

    def top_conditions(self) -> list[ConditionNode]:
        """판정 카드에 한 줄씩 보일 조건. 루트가 all이면 그 자식들, 아니면 루트 하나."""
        if self.root.all_ is not None:
            return self.root.all_
        return [self.root]
