from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.schemas import Input, PositiveQuantity, Record, UTCDateTime

IssueKind = Literal["internal_use", "internal_damage"]
IssueStatus = Literal["pending", "posted", "cancelled"]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class IssueItemInput(Input):
    product_id: int = Field(strict=True, gt=0)
    quantity: PositiveQuantity


class IssueAction(Input):
    idempotency_key: UUID


class IssueInput(IssueAction):
    kind: IssueKind
    note: Reason
    items: list[IssueItemInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_items(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("同一单据中的商品不可重复")
        return self


class IssueCancel(IssueAction):
    reason: Reason


class IssueItemView(Record):
    product_id: int
    sku: str
    product_name: str
    base_unit: str
    quantity: int
    available: int | None = None
    blocked_reason: str | None = None


class IssueView(Record):
    id: int
    number: str
    kind: IssueKind
    status: IssueStatus
    note: str
    created_by: int
    applicant_name: str
    created_at: UTCDateTime
    handled_at: UTCDateTime | None
    handler_name: str | None
    cancel_reason: str | None
    items: list[IssueItemView]
