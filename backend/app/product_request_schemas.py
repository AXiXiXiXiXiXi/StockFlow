from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.schemas import Input, PositiveQuantity, ProductFields, Record, ShortName, UTCDateTime

RequestStatus = Literal["pending", "returned", "approved"]
Revision = Annotated[int, Field(strict=True, gt=0)]


class Submission(ProductFields):
    category_id: Annotated[int, Field(strict=True, gt=0)] | None = None
    proposed_category_name: ShortName | None = None
    pack_size: PositiveQuantity
    idempotency_key: UUID

    @model_validator(mode="after")
    def check_category_choice(self):
        if (self.category_id is None) == (self.proposed_category_name is None):
            raise ValueError("请选择已有分类或填写要申请的新分类名称")
        return self


class Resubmission(Submission):
    revision: Revision


class Approval(Input):
    revision: Revision
    idempotency_key: UUID


class ReturnForChanges(Approval):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class ProductRequestView(ProductFields, Record):
    id: int
    category_id: int | None
    category_name: str
    proposed_category_name: str | None
    status: RequestStatus
    revision: int
    applicant_id: int
    applicant_name: str
    submitted_at: UTCDateTime
    reviewed_at: UTCDateTime | None
    review_note: str | None
    product_id: int | None
