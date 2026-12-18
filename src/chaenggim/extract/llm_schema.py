"""LLM이 채우는 출력 모양.

판정용 ConditionSet보다 단순하게 했다: 근거는 조건마다 (segment_id, quote) 하나,
start/end는 LLM이 아니라 코드가 채운다 (06 7-1).
"""

from __future__ import annotations

from typing import Literal

from pydantic import BaseModel, Field


class LLMTableRef(BaseModel):
    table: str = Field(description="tables에 정의한 기준표 ID")
    key: list[str] = Field(description="조회 키로 쓸 필드 이름들, 순서대로")


Scalar = str | float | bool


class LLMNode(BaseModel):
    id: str | None = None
    kind: Literal["eligibility", "exclusion"] | None = None
    label: str | None = Field(default=None, description="사용자에게 보일 짧은 이름")
    how_to_check: str | None = Field(default=None, description="확인 필요일 때 사용자가 확인하는 방법")
    segment_id: str | None = None
    quote: str | None = Field(default=None, description="근거 문장. 원문을 한 글자도 바꾸지 말고 그대로 복사")
    field: str | None = Field(default=None, description="필드 사전의 필드 이름. 트리 노드면 비움")
    op: (
        Literal[
            "eq",
            "ne",
            "in",
            "not_in",
            "lt",
            "lte",
            "gt",
            "gte",
            "between",
            "intersects",
            "is_true",
            "is_false",
            "exists",
        ]
        | None
    ) = None
    value: Scalar | list[Scalar] | LLMTableRef | None = None
    all: list[LLMNode] | None = None
    any: list[LLMNode] | None = None
    not_: LLMNode | None = Field(default=None, alias="not")
    confidence: float | None = Field(default=None, description="0~1, 이 조건을 정확히 옮겼다는 확신")

    model_config = {"populate_by_name": True}


class LLMHint(BaseModel):
    label: str
    reason: str | None = None
    when: LLMNode | None = None
    segment_id: str
    quote: str


class LLMTableRow(BaseModel):
    key: list[str] = Field(description='조회 키 값들. 예: ["1", "employee"]')
    value: float


class LLMTable(BaseModel):
    table: str
    segment_id: str
    quote: str = Field(description="표 제목이나 첫 줄을 원문 그대로")
    rows: list[LLMTableRow]


class ExtractionOutput(BaseModel):
    reference_date: str = Field(description="나이·기간 계산 기준일 ISO 날짜. 보통 신청 마감일")
    reference_date_type: Literal["application_start", "application_end", "notice_date", "fixed"]
    conditions: list[LLMNode] = Field(description="최상위 조건들. 모두 만족해야 신청 대상 (all)")
    selection: list[LLMHint] = []
    documents: list[LLMHint] = []
    maintenance: list[LLMHint] = []
    tables: list[LLMTable] = []
    unmapped: list[str] = Field(default=[], description="필드 사전으로 표현 못 한 조건 문장")
