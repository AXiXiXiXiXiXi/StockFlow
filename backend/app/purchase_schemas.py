from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.schemas import Input, PositiveQuantity, Record, Unit, UTCDateTime

PurchaseStatus = Literal["draft", "confirmed", "partial", "completed", "closed"]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Identifier = Annotated[int, Field(strict=True, gt=0)]


class PurchaseAction(Input):
    idempotency_key: UUID


class PurchaseConfirm(PurchaseAction):
    revision: int = Field(gt=0, strict=True)


class PurchaseClose(PurchaseConfirm):
    note: Reason


class OrderPackaging(Input):
    base_unit: Unit
    purchase_unit: Unit
    pack_size: PositiveQuantity


class OrderItemInput(Input):
    product_id: Identifier
    packages: PositiveQuantity
    unit_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)
    expected_packaging: OrderPackaging | None = None

    @model_validator(mode="after")
    def check_amount(self):
        if self.unit_price * self.packages >= Decimal("1000000000000000000"):
            raise ValueError("该明细金额超出支持范围")
        return self


class OrderInput(PurchaseAction):
    supplier_id: Identifier
    business_date: date
    note: Note = ""
    items: list[OrderItemInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_items(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("同一采购单的商品不可重复")
        return self


class OrderUpdate(OrderInput):
    revision: int = Field(gt=0, strict=True)


class ReceiptItemInput(Input):
    order_item_id: Identifier
    quantity: PositiveQuantity
    unit: Literal["purchase", "base"]


class ReceiptInput(PurchaseAction):
    revision: int | None = Field(default=None, gt=0, strict=True)
    business_date: date
    note: Note = ""
    items: list[ReceiptItemInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_items(self):
        if len({item.order_item_id for item in self.items}) != len(self.items):
            raise ValueError("同一采购明细只能录入一次")
        return self


class ReturnItemInput(Input):
    receipt_item_id: Identifier
    quantity: PositiveQuantity


class ReturnInput(PurchaseAction):
    receipt_id: Identifier
    business_date: date
    note: Reason
    items: list[ReturnItemInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_items(self):
        if len({item.receipt_item_id for item in self.items}) != len(self.items):
            raise ValueError("本次退货单的来源明细不可重复")
        return self


class CorrectionItemInput(Input):
    receipt_item_id: Identifier
    quantity_delta: int = Field(strict=True, ge=-999_999_999, le=999_999_999)

    @model_validator(mode="after")
    def check_delta(self):
        if not self.quantity_delta:
            raise ValueError("更正数量差额不能为零")
        return self


class CorrectionInput(PurchaseAction):
    note: Reason
    items: list[CorrectionItemInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_items(self):
        if len({item.receipt_item_id for item in self.items}) != len(self.items):
            raise ValueError("本次更正的来源明细不可重复")
        return self


class OrderItemView(Record):
    id: int
    product_id: int
    sku: str
    product_name: str
    base_unit: str
    purchase_unit: str
    pack_size: int
    packages: int
    unit_price: Decimal
    ordered_quantity: int
    received_quantity: int
    closed_quantity: int
    returned_quantity: int
    remaining_quantity: int
    received_amount: Decimal
    returned_amount: Decimal


class OrderSummary(Record):
    id: int
    number: str
    supplier_id: int
    supplier_name: str
    business_date: date
    status: PurchaseStatus
    revision: int
    note: str
    created_at: UTCDateTime
    confirmed_at: UTCDateTime | None
    closed_at: UTCDateTime | None
    close_reason: str | None
    items: list[OrderItemView]


class DraftCopySupplier(Record):
    id: int
    name: str


class DraftCopyProduct(OrderPackaging):
    id: int
    sku: str
    name: str


class DraftCopyPreview(Record):
    number: str
    supplier_name: str
    supplier: DraftCopySupplier | None
    items: list[OrderItemView]
    products: list[DraftCopyProduct]


class ReceiptItemView(Record):
    id: int
    order_item_id: int
    quantity: int
    input_quantity: int
    input_unit: str
    amount: Decimal
    effective_quantity: int
    returned_quantity: int


class PostingView(Record):
    id: int
    business_date: date
    note: str
    created_at: UTCDateTime
    created_by: int


class ReceiptView(PostingView):
    order_id: int
    items: list[ReceiptItemView]


class ReturnItemView(Record):
    id: int
    receipt_item_id: int
    quantity: int
    amount: Decimal


class ReturnView(PostingView):
    receipt_id: int
    items: list[ReturnItemView]


class CorrectionItemView(Record):
    id: int
    receipt_item_id: int
    quantity_delta: int
    amount_delta: Decimal


class CorrectionView(PostingView):
    receipt_id: int
    items: list[CorrectionItemView]


class OrderDetail(OrderSummary):
    receipts: list[ReceiptView]
    returns: list[ReturnView]
    corrections: list[CorrectionView]
