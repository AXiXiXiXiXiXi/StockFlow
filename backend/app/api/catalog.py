from typing import Annotated

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select

from app.api.common import Database, Page, paginate, payload
from app.models import Category, Product, Supplier, User
from app.schemas import CategoryInput, CategoryView, ProductInput, ProductView, SupplierInput, SupplierView
from app.services.catalog import delete_category, delete_product, save_category, save_product, save_supplier
from app.services.security import require

router = APIRouter(tags=["基础资料"])
ProductReader = Annotated[User, Depends(require("products:read"))]
ProductWriter = Annotated[User, Depends(require("products:write"))]
SupplierReader = Annotated[User, Depends(require("suppliers:read"))]
SupplierWriter = Annotated[User, Depends(require("suppliers:write"))]
Search = Annotated[str, Query(max_length=120)]


@router.get("/categories")
def categories(db: Database, page: Page, _actor: ProductReader, q: Search = "", active: bool | None = None):
    statement = select(Category).order_by(Category.name, Category.id)
    if q.strip():
        statement = statement.where(Category.name.icontains(q.strip(), autoescape=True))
    if active is not None:
        statement = statement.where(Category.active == active)
    return paginate(db, statement, page, CategoryView.model_validate)


@router.post("/categories", status_code=201)
def add_category(data: CategoryInput, db: Database, actor: ProductWriter):
    return payload(CategoryView.model_validate(save_category(db, data, actor.id)))


@router.put("/categories/{category_id}")
def edit_category(category_id: int, data: CategoryInput, db: Database, actor: ProductWriter):
    return payload(CategoryView.model_validate(save_category(db, data, actor.id, category_id)))


@router.delete("/categories/{category_id}")
def remove_category(category_id: int, db: Database, actor: ProductWriter):
    delete_category(db, category_id, actor.id)
    return payload({"deleted": True})


@router.get("/products")
def products(
    db: Database, page: Page, _actor: ProductReader, q: Search = "",
    active: bool | None = None, category_id: int | None = None,
):
    statement = select(Product).order_by(Product.id.desc())
    if q.strip():
        value = q.strip()
        statement = statement.where(
            Product.name.icontains(value, autoescape=True) | Product.sku.icontains(value, autoescape=True),
        )
    if active is not None:
        statement = statement.where(Product.active == active)
    if category_id is not None:
        statement = statement.where(Product.category_id == category_id)
    return paginate(db, statement, page, ProductView.model_validate)


@router.post("/products", status_code=201)
def add_product(data: ProductInput, db: Database, actor: ProductWriter):
    return payload(ProductView.model_validate(save_product(db, data, actor.id)))


@router.put("/products/{product_id}")
def edit_product(product_id: int, data: ProductInput, db: Database, actor: ProductWriter):
    return payload(ProductView.model_validate(save_product(db, data, actor.id, product_id)))


@router.delete("/products/{product_id}")
def remove_product(product_id: int, db: Database, actor: ProductWriter):
    delete_product(db, product_id, actor.id)
    return payload({"deleted": True})


@router.get("/suppliers")
def suppliers(db: Database, page: Page, _actor: SupplierReader, q: Search = "", active: bool | None = None):
    statement = select(Supplier).order_by(Supplier.id.desc())
    if q.strip():
        value = q.strip()
        statement = statement.where(
            Supplier.name.icontains(value, autoescape=True)
            | Supplier.code.icontains(value, autoescape=True)
            | Supplier.contact_name.icontains(value, autoescape=True),
        )
    if active is not None:
        statement = statement.where(Supplier.active == active)
    return paginate(db, statement, page, SupplierView.model_validate)


@router.post("/suppliers", status_code=201)
def add_supplier(data: SupplierInput, db: Database, actor: SupplierWriter):
    return payload(SupplierView.model_validate(save_supplier(db, data, actor.id)))


@router.put("/suppliers/{supplier_id}")
def edit_supplier(supplier_id: int, data: SupplierInput, db: Database, actor: SupplierWriter):
    return payload(SupplierView.model_validate(save_supplier(db, data, actor.id, supplier_id)))
