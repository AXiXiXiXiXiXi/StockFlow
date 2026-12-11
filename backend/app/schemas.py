from datetime import date, datetime, timezone
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, PlainSerializer, StringConstraints, model_validator

from app.permissions import RoleCode

ShortName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=80)]
ItemName = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=120)]
Unit = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=20)]
Code = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=64)]
Username = Annotated[str, StringConstraints(
    strip_whitespace=True, to_lower=True, min_length=3, max_length=64, pattern=r"^[a-zA-Z0-9_.-]+$",
)]
Password = Annotated[str, StringConstraints(min_length=12, max_length=128)]
Quantity = Annotated[int, Field(strict=True, ge=0, le=999_999_999)]
PositiveQuantity = Annotated[int, Field(strict=True, gt=0, le=999_999_999)]
UTCDateTime = Annotated[datetime, PlainSerializer(
    lambda value: value.replace(tzinfo=timezone.utc).isoformat(), return_type=str, when_used="json",
)]


class Input(BaseModel):
    model_config = ConfigDict(extra="forbid")


class Record(BaseModel):
    model_config = ConfigDict(from_attributes=True)


class Pagination(Input):
    page: int = Field(default=1, ge=1, le=100000)
    page_size: int = Field(default=20, ge=1, le=100)


class Login(Input):
    username: Username
    password: Annotated[str, StringConstraints(min_length=1, max_length=128)]


class RoleView(Record):
    code: RoleCode
    name: str


class AccountSettings(Input):
    display_name: ShortName
    role_codes: list[RoleCode] = Field(min_length=1, max_length=4)
    primary_role_code: RoleCode
    active: bool = True

    @model_validator(mode="after")
    def check_roles(self):
        if len(set(self.role_codes)) != len(self.role_codes):
            raise ValueError("角色不可重复")
        if self.primary_role_code not in self.role_codes:
            raise ValueError("主要岗位必须包含在已分配的角色内")
        return self


class AccountCreate(AccountSettings):
    username: Username
    password: Password


class AccountUpdate(AccountSettings):
    password: Password | None = None


class AccountView(Record):
    id: int
    username: str
    display_name: str
    roles: list[RoleView]
    primary_role_code: RoleCode
    active: bool
    created_at: UTCDateTime


class CategoryInput(Input):
    name: ShortName
    active: bool = True


class CategoryView(CategoryInput, Record):
    id: int


class ProductFields(Input):
    sku: Code
    name: ItemName
    category_id: int = Field(gt=0, strict=True)
    base_unit: Unit
    purchase_unit: Unit
    pack_size: PositiveQuantity = 1
    low_stock_threshold: Quantity | None = None

    @model_validator(mode="after")
    def check_units(self):
        if self.base_unit == self.purchase_unit and self.pack_size != 1:
            raise ValueError("采购单位与基础单位相同时，换算数量必须为 1")
        return self


class ProductInput(ProductFields):
    active: bool = True


class ProductView(ProductInput, Record):
    id: int
    category: CategoryView


class SupplierInput(Input):
    code: Code
    name: ItemName
    contact_name: str = Field(default="", max_length=80)
    phone: str = Field(default="", max_length=40)
    note: str = Field(default="", max_length=500)
    active: bool = True


class SupplierView(SupplierInput, Record):
    id: int


class OpeningItem(Input):
    product_id: int = Field(strict=True, gt=0)
    quantity: PositiveQuantity


class OpeningStock(Input):
    idempotency_key: UUID
    business_date: date
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    items: list[OpeningItem] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_items(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("同一单据中的商品不可重复")
        return self


class BalanceView(Record):
    product_id: int
    product: ProductView
    on_hand: int
    reserved: int
    available: int
    opened_at: UTCDateTime | None
    pending_adjustment_id: int | None


class ProductLabel(Record):
    id: int
    sku: str
    name: str
    base_unit: str


class AdjustmentItemView(Record):
    id: int
    product_id: int
    quantity_delta: int
    product: ProductLabel
    book_quantity_at_count: int | None = None
    counted_quantity: int | None = None


class AdjustmentOrderReservation(Record):
    order_id: int
    order_number: str
    customer_name: str
    quantity: int


class AdjustmentLinePreview(Record):
    product_id: int
    on_hand: int
    reserved: int
    projected_on_hand: int
    reservation_gap: int
    orders: list[AdjustmentOrderReservation]


class AdjustmentView(Record):
    id: int
    kind: str
    business_date: date
    note: str
    created_by: int
    created_at: UTCDateTime
    items: list[AdjustmentItemView]
    status: Literal["posted", "pending", "cancelled"]
    posted_at: UTCDateTime | None
    posted_by: int | None
    cancel_reason: str | None
    next_action: Literal["coordinate", "review"] | None = None
    can_post: bool = False
    preview: list[AdjustmentLinePreview] = Field(default_factory=list)


class StockChangeItem(Input):
    product_id: int = Field(strict=True, gt=0)
    quantity_delta: int | None = Field(default=None, strict=True, ge=-999_999_999, le=999_999_999)
    expected_on_hand: int | None = Field(default=None, strict=True, ge=0, le=9_007_199_254_740_991)
    counted_quantity: int | None = Field(default=None, strict=True, ge=0, le=9_007_199_254_740_991)

    @model_validator(mode="after")
    def check_delta(self):
        if self.expected_on_hand is None and self.counted_quantity is None:
            if not self.quantity_delta:
                raise ValueError("库存调整数量不能为零")
        elif self.quantity_delta is not None or self.expected_on_hand is None or self.counted_quantity is None:
            raise ValueError("盘点须同时提供账面与实盘数量")
        elif self.expected_on_hand == self.counted_quantity:
            raise ValueError("账面与实盘相同，无需调整")
        elif abs(self.counted_quantity - self.expected_on_hand) > 999_999_999:
            raise ValueError("库存调整数量超出支持范围")
        return self


class StockChange(Input):
    idempotency_key: UUID
    business_date: date
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]
    items: list[StockChangeItem] = Field(min_length=1, max_length=100)

    @model_validator(mode="after")
    def check_items(self):
        if len({item.product_id for item in self.items}) != len(self.items):
            raise ValueError("同一调整单中的商品不可重复")
        return self


class CancelAdjustment(Input):
    note: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=500)]


class AuditView(Record):
    id: int
    actor_id: int | None
    action: str
    target_type: str
    target_id: int | None
    result: Literal["success", "failure"]
    details: dict
    created_at: UTCDateTime
