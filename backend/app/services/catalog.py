from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, lazyload

from app.api.common import ApiError, audit
from app.models import Category, InventoryBalance, Product, Supplier
from app.purchase_models import PurchaseOrder, PurchaseOrderItem
from app.schemas import CategoryInput, ProductInput, SupplierInput
from app.services.inventory import has_stock_history
from app.services.transactions import delete_with_audit


def _stage_record(db: Session, record, actor_id: int, entity: str, creating: bool) -> None:
    db.flush()
    audit(
        db, actor_id, f"{entity}.{'create' if creating else 'update'}", entity,
        record.id, details={"name": record.name, "active": record.active},
    )


def _save(db: Session, record, actor_id: int, entity: str, creating: bool, conflict: str):
    try:
        _stage_record(db, record, actor_id, entity, creating)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "DUPLICATE_RECORD", conflict) from None
    return record


def stage_category(db: Session, data: CategoryInput, actor_id: int, record_id: int | None = None) -> Category:
    record = db.get(Category, record_id, with_for_update=True) if record_id else Category()
    if record is None:
        raise ApiError(404, "NOT_FOUND", "商品分类不存在")
    if not data.active and record_id:
        active_product = db.scalar(
            select(Product.id).where(Product.category_id == record_id, Product.active.is_(True)).limit(1)
        )
        if active_product:
            raise ApiError(409, "CATEGORY_IN_USE", "请先迁移或停用该分类下的在用商品")
    record.name = data.name
    record.active = data.active
    db.add(record)
    _stage_record(db, record, actor_id, "category", record_id is None)
    return record


def save_category(db: Session, data: CategoryInput, actor_id: int, record_id: int | None = None):
    try:
        record = stage_category(db, data, actor_id, record_id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "DUPLICATE_RECORD", "该分类名称已存在") from None
    return record


def delete_category(db: Session, record_id: int, actor_id: int):
    record = db.get(Category, record_id, with_for_update=True)
    if record is None:
        raise ApiError(404, "NOT_FOUND", "商品分类不存在")
    delete_with_audit(db, record, actor_id, "category", details={"name": record.name},
                      in_use="此分类下仍有商品，请先将商品移到其他分类")


def stage_product(db: Session, data: ProductInput, actor_id: int, record_id: int | None = None) -> Product:
    category = db.get(Category, data.category_id, with_for_update=True)
    if category is None or (data.active and not category.active):
        raise ApiError(409, "INVALID_CATEGORY", "请选择可用于此商品的分类")
    record = db.get(
        Product, record_id, with_for_update=True, options=[lazyload(Product.category)],
    ) if record_id else Product()
    if record is None:
        raise ApiError(404, "NOT_FOUND", "商品不存在")
    if record_id and record.base_unit != data.base_unit:
        balance = db.get(InventoryBalance, record_id, with_for_update=True)
        if balance and (balance.opened_at or balance.on_hand or balance.reserved or balance.pending_adjustment_id
                        or has_stock_history(db, record_id)):
            raise ApiError(409, "UNIT_IN_USE", "已有库存记录的商品不能修改基础单位")
        confirmed_purchase = db.scalar(
            select(PurchaseOrderItem.id).join(PurchaseOrder).where(
                PurchaseOrderItem.product_id == record_id, PurchaseOrder.confirmed_at.is_not(None),
            ).limit(1)
        )
        if confirmed_purchase:
            raise ApiError(409, "UNIT_IN_USE", "已有确认采购单的商品不能修改基础单位")

    previous_active = record.active
    for field, value in data.model_dump().items():
        setattr(record, field, value)
    record.category = category
    db.add(record)
    db.flush()
    if record_id is None:
        db.add(InventoryBalance(product_id=record.id))
    audit(db, actor_id, "product.create" if record_id is None else "product.update", "product", record.id,
          details={"sku": record.sku, "name": record.name, "active": record.active,
                   "previous_active": previous_active})
    return record


def save_product(db: Session, data: ProductInput, actor_id: int, record_id: int | None = None):
    try:
        record = stage_product(db, data, actor_id, record_id)
        db.commit()
    except IntegrityError:
        db.rollback()
        raise ApiError(409, "DUPLICATE_RECORD", "该商品编号已存在") from None
    return record


def delete_product(db: Session, record_id: int, actor_id: int):
    record = db.get(Product, record_id, with_for_update=True, options=[lazyload(Product.category)])
    if record is None:
        raise ApiError(404, "NOT_FOUND", "商品不存在")
    balance = db.get(InventoryBalance, record_id, with_for_update=True)
    in_use = "此商品已有库存记录或单据，请通过编辑停用商品"
    if balance is not None:
        if balance.opened_at or balance.on_hand or balance.reserved or balance.pending_adjustment_id:
            raise ApiError(409, "RECORD_IN_USE", in_use)
        db.delete(balance)
    delete_with_audit(db, record, actor_id, "product", details={"name": record.name, "sku": record.sku}, in_use=in_use)


def save_supplier(db: Session, data: SupplierInput, actor_id: int, record_id: int | None = None):
    record = db.get(Supplier, record_id, with_for_update=True) if record_id else Supplier()
    if record is None:
        raise ApiError(404, "NOT_FOUND", "供应商不存在")
    for field, value in data.model_dump().items():
        setattr(record, field, value)
    db.add(record)
    return _save(db, record, actor_id, "supplier", record_id is None, "该供应商编号已存在")
