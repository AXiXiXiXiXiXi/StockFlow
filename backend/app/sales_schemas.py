from datetime import date
from decimal import Decimal
from typing import Annotated, Literal
from uuid import UUID

from pydantic import Field, StringConstraints, model_validator

from app.schemas import BalanceView, Input, PositiveQuantity, Quantity, Record, UTCDateTime

SalesStatus = Literal["draft", "confirmed", "partial", "completed", "closed"]
Reason = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
Note = Annotated[str, StringConstraints(strip_whitespace=True, max_length=500)]
Identifier = Annotated[int, Field(strict=True, gt=0)]


class SalesAction(Input):
    idempotency_key: UUID


class OrderConfirmation(SalesAction):
    revision: int = Field(gt=0, strict=True)


class OrderClose(OrderConfirmation):
    note: Reason


class OrderItemInput(Input):
    product_id: Identifier
    quantity: PositiveQuantity
    unit_price: Decimal = Field(ge=0, max_digits=12, decimal_places=2)


class OrderInput(SalesAction):
    customer_name: Annotated[str, StringConstraints(strip_whitespace=True, max_length=120)] = ""
    business_date: date
    note: Note = ""
    items: list[OrderItemInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_items(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("同一销售单的商品不可重复")
        return self


class OrderUpdate(OrderInput):
    revision: int = Field(gt=0, strict=True)


class CommonSalesProduct(Record):
    balance: BalanceView
    order_count: int


class ShipmentPackagingInput(Input):
    boxes: PositiveQuantity
    loose_quantity: Quantity
    pack_size: PositiveQuantity


class ShipmentItemInput(Input):
    order_item_id: Identifier
    quantity: PositiveQuantity
    packaging: ShipmentPackagingInput | None = None

    @model_validator(mode="after")
    def check_packaging_quantity(self):
        pack = self.packaging
        if pack and self.quantity != pack.boxes * pack.pack_size + pack.loose_quantity:
            raise ValueError("出库数量必须等于整箱换算数量加零散数量")
        return self


class ShipmentInput(SalesAction):
    business_date: date
    note: Note = ""
    items: list[ShipmentItemInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_items(self):
        if len({item.order_item_id for item in self.items}) != len(self.items):
            raise ValueError("同一销售明细只能在本次出库中录入一次")
        return self


class ShipmentPreviewLine(Record):
    order_item_id: int
    sku: str
    product_name: str
    base_unit: str
    remaining_quantity: int
    on_hand: int | None
    shippable_quantity: int
    pack_size: int | None = None
    stock_note: str | None = None


class ReturnItemInput(Input):
    shipment_item_id: Identifier
    quantity: PositiveQuantity
    restocked_quantity: Quantity
    damage_reason: Note = ""

    @model_validator(mode="after")
    def check_quantities(self):
        if self.restocked_quantity > self.quantity:
            raise ValueError("重新入库数量不能超过退回数量")
        if self.restocked_quantity < self.quantity and not self.damage_reason:
            raise ValueError("有坏品时请填写原因")
        return self


class ReturnInput(SalesAction):
    shipment_id: Identifier
    business_date: date
    note: Reason
    items: list[ReturnItemInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_items(self):
        if len({item.shipment_item_id for item in self.items}) != len(self.items):
            raise ValueError("本次退货单的来源明细不可重复")
        return self


class CorrectionItemInput(Input):
    shipment_item_id: Identifier
    quantity_delta: int = Field(strict=True, ge=-999_999_999, le=999_999_999)

    @model_validator(mode="after")
    def check_delta(self):
        if not self.quantity_delta:
            raise ValueError("更正数量差额不能为零")
        return self


class CorrectionInput(SalesAction):
    note: Reason
    items: list[CorrectionItemInput] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_items(self):
        if len({item.shipment_item_id for item in self.items}) != len(self.items):
            raise ValueError("本次更正的来源明细不可重复")
        return self


class OrderItemView(Record):
    id: int
    product_id: int
    sku: str
    product_name: str
    base_unit: str
    unit_price: Decimal
    ordered_quantity: int
    reserved_quantity: int
    shipped_quantity: int
    closed_quantity: int
    returned_quantity: int
    remaining_quantity: int


class OrderSummary(Record):
    id: int
    number: str
    customer_name: str
    business_date: date
    status: SalesStatus
    revision: int
    note: str
    created_at: UTCDateTime
    confirmed_at: UTCDateTime | None
    closed_at: UTCDateTime | None
    close_reason: str | None
    items: list[OrderItemView]


class PostingView(Record):
    id: int
    business_date: date
    note: str
    created_at: UTCDateTime
    created_by: int


class ShipmentItemView(Record):
    id: int
    order_item_id: int
    quantity: int
    effective_quantity: int
    returned_quantity: int
    amount: Decimal


class ShipmentView(PostingView):
    order_id: int
    items: list[ShipmentItemView]


class ReturnItemView(Record):
    id: int
    shipment_item_id: int
    quantity: int
    restocked_quantity: int
    damaged_quantity: int
    damage_reason: str
    amount: Decimal


class ReturnView(PostingView):
    shipment_id: int
    items: list[ReturnItemView]


class CorrectionItemView(Record):
    id: int
    shipment_item_id: int
    quantity_delta: int
    amount_delta: Decimal


class CorrectionView(PostingView):
    shipment_id: int
    items: list[CorrectionItemView]


class OrderDetail(OrderSummary):
    shipments: list[ShipmentView]
    returns: list[ReturnView]
    corrections: list[CorrectionView]
