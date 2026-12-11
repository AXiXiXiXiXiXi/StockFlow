from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.api.common import ApiError, audit
from app.models import Category, Product, ProductRequest, User
from app.product_request_schemas import Approval, ReturnForChanges, Submission
from app.schemas import CategoryInput, ProductInput
from app.services.catalog import stage_category, stage_product
from app.services.security import utc_now


def get_request(
    db: Session, request_id: int, *, applicant_id: int | None = None, lock: bool = False,
) -> ProductRequest:
    statement = select(ProductRequest).where(ProductRequest.id == request_id)
    if applicant_id is not None:
        statement = statement.where(ProductRequest.applicant_id == applicant_id)
    if lock:
        statement = statement.with_for_update()
    record = db.scalar(statement)
    if record is None:
        raise ApiError(404, "NOT_FOUND", "新品申请不存在")
    return record


def _check_state(record: ProductRequest, revision: int | None, required_status: str) -> None:
    if record.status != required_status or record.revision != revision:
        raise ApiError(409, "REQUEST_CHANGED", "申请状态已变化，请刷新详情")


def _ensure_new_sku(db: Session, sku: str) -> None:
    if db.scalar(select(Product.id).where(Product.sku == sku)) is not None:
        raise ApiError(409, "SKU_EXISTS", "该商品编号已存在于商品管理，请核对后使用其他编号")


def _submitted_category_name(db: Session, data: Submission) -> str:
    if data.proposed_category_name is not None:
        existing = db.scalar(select(Category).where(Category.name == data.proposed_category_name))
        if existing is not None and existing.active:
            raise ApiError(409, "CATEGORY_EXISTS", "已有同名分类，请在已有分类中选择")
        if existing is not None:
            raise ApiError(409, "CATEGORY_INACTIVE", "同名分类已停用，请联系管理员核对")
        return data.proposed_category_name
    category = db.get(Category, data.category_id, with_for_update=True)
    if category is None or not category.active:
        raise ApiError(409, "INVALID_CATEGORY", "请选择已启用的商品分类")
    return category.name


def _approve_new_category(db: Session, name: str, actor_id: int) -> Category:
    lookup = select(Category).where(Category.name == name).with_for_update()
    category = db.scalar(lookup)
    if category is None:
        try:
            with db.begin_nested():
                return stage_category(db, CategoryInput(name=name), actor_id)
        except IntegrityError as error:
            if not error.orig.args or error.orig.args[0] != 1062:
                raise
            category = db.scalar(lookup)
            if category is None:
                raise ApiError(409, "CATEGORY_CHANGED", "分类刚发生变化，请重新审核") from None
    if not category.active:
        raise ApiError(409, "CATEGORY_INACTIVE", "同名分类已停用，请启用分类或退回申请")
    return category


def submit(db: Session, data: Submission, actor: User, *, request_id: int | None = None,
           revision: int | None = None) -> int:
    if request_id is None:
        record = ProductRequest(applicant_id=actor.id, revision=0)
    else:
        record = get_request(db, request_id, applicant_id=actor.id, lock=True)
        _check_state(record, revision, "returned")

    _ensure_new_sku(db, data.sku)
    category_name = _submitted_category_name(db, data)
    for field, value in data.model_dump(exclude={"idempotency_key", "revision"}).items():
        setattr(record, field, value)
    record.category_name = category_name
    record.applicant_name = actor.display_name
    record.submitted_at = utc_now()
    record.status = "pending"
    record.revision += 1
    record.reviewed_at = None
    record.reviewed_by = None
    record.review_note = None
    db.add(record)
    db.flush()
    audit(
        db, actor.id, "product_request.submit" if request_id is None else "product_request.resubmit",
        "product_request", record.id, details={
            "sku": record.sku, "revision": record.revision, "proposed_category_name": record.proposed_category_name,
        },
    )
    return record.id


def review(db: Session, request_id: int, data: Approval, actor: User) -> int:
    record = get_request(db, request_id, lock=True)
    _check_state(record, data.revision, "pending")
    if record.applicant_id == actor.id:
        raise ApiError(403, "OWN_REQUEST", "请由其他管理员审核这条申请")

    if isinstance(data, ReturnForChanges):
        record.status = "returned"
        record.review_note = data.note
        action = "product_request.return"
    else:
        _ensure_new_sku(db, record.sku)
        if record.proposed_category_name is not None:
            category = _approve_new_category(db, record.proposed_category_name, actor.id)
            record.category_id = category.id
            record.category_name = category.name
        if record.category_id is None:
            raise ApiError(409, "INVALID_CATEGORY", "原商品分类已删除，请退回并重新选择")
        product = stage_product(db, ProductInput(
            sku=record.sku, name=record.name, category_id=record.category_id,
            base_unit=record.base_unit, purchase_unit=record.purchase_unit,
            pack_size=record.pack_size, low_stock_threshold=record.low_stock_threshold, active=True,
        ), actor.id)
        record.product_id = product.id
        record.status = "approved"
        action = "product_request.approve"

    record.reviewed_by = actor.id
    record.reviewed_at = utc_now()
    record.revision += 1
    audit(db, actor.id, action, "product_request", record.id, details={
        "sku": record.sku, "revision": record.revision, "product_id": record.product_id,
        "note": record.review_note, "category_id": record.category_id,
        "proposed_category_name": record.proposed_category_name,
    })
    return record.id
