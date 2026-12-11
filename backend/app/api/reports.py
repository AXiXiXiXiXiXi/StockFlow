from collections.abc import Iterator
from datetime import date
from typing import Annotated, Literal

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.common import ApiError, Page, paginate, payload
from app.db import engine
from app.models import User
from app.services import reports as service
from app.services.security import require

router = APIRouter(prefix="/reports", tags=["经营分析"])
ReportReader = Annotated[User, Depends(require("reports:read"))]
TransactionKind = Literal[
    "sales_shipment", "shipment_correction", "sales_return",
    "purchase_receipt", "receipt_correction", "purchase_return",
]
Search = Annotated[str, Query(max_length=120)]
report_engine = engine.execution_options(isolation_level="REPEATABLE READ")


def report_session() -> Iterator[Session]:
    # The chart rollups and the detail page must see the same committed postings.
    with Session(report_engine) as session:
        yield session


ReportDatabase = Annotated[Session, Depends(report_session)]


def _details(db, page, start, end, business_date, kind, q):
    if business_date:
        if not start <= business_date <= end:
            raise ApiError(422, "REPORT_DATES", "明细日期应在统计范围内")
        start = end = business_date
    events = service.transaction_events(start, end)
    statement = select(events).order_by(
        events.c.business_date.desc(), events.c.posted_at.desc(), events.c.kind, events.c.line_id.desc(),
    )
    if kind:
        statement = statement.where(events.c.kind == kind)
    if q.strip():
        value = q.strip()
        statement = statement.where(
            events.c.sku.icontains(value, autoescape=True) | events.c.product_name.icontains(value, autoescape=True),
        )
    return paginate(db, statement, page, service.transaction_view, scalar=False)


@router.get("/overview")
def overview(
    db: ReportDatabase, page: Page, _actor: ReportReader,
    date_from: date | None = None, date_to: date | None = None, business_date: date | None = None,
    kind: TransactionKind | None = None, q: Search = "",
):
    start, end = service.report_period(date_from, date_to)
    result = service.overview(db, start, end)
    result["transactions"] = _details(db, page, start, end, business_date, kind, q)
    return payload(result)


@router.get("/transactions")
def transactions(
    db: ReportDatabase, page: Page, _actor: ReportReader,
    date_from: date | None = None, date_to: date | None = None, business_date: date | None = None,
    kind: TransactionKind | None = None, q: Search = "",
):
    start, end = service.report_period(date_from, date_to)
    return _details(db, page, start, end, business_date, kind, q)
