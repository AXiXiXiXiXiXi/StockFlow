from collections.abc import Callable
from datetime import date, datetime, timedelta, timezone
from hashlib import sha256
from json import dumps

from sqlalchemy.exc import IntegrityError, OperationalError
from sqlalchemy.orm import Session

from app.api.common import ApiError, audit
from app.models import OperationRequest


def current_business_date() -> date:
    return datetime.now(timezone(timedelta(hours=8))).date()


def check_business_date(value: date, earliest: date | None = None):
    if value > current_business_date():
        raise ApiError(422, "FUTURE_DATE", "业务日期不能晚于今天")
    if earliest and value < earliest:
        raise ApiError(422, "EARLY_BUSINESS_DATE", "业务日期不能早于来源单据")


def fingerprint(data: dict) -> str:
    return sha256(dumps(data, sort_keys=True).encode()).hexdigest()


def delete_with_audit(db: Session, record, actor_id: int, entity: str, *, details: dict, in_use: str):
    audit(db, actor_id, f"{entity}.delete", entity, record.id, details=details)
    db.delete(record)
    try:
        db.commit()
    except IntegrityError as error:
        db.rollback()
        if error.orig.args and error.orig.args[0] == 1451:
            raise ApiError(409, "RECORD_IN_USE", in_use) from None
        raise
    except OperationalError as error:
        db.rollback()
        if error.orig.args and error.orig.args[0] in {1205, 1213}:
            raise ApiError(409, "RECORD_BUSY", "记录正在被其他操作使用，请稍后重试") from None
        raise


def write_once(
    db: Session, actor_id: int, scope: str, key: str, data: dict, work: Callable[[], int],
) -> tuple[int, bool]:
    signature = fingerprint(data)
    identity = (actor_id, scope, key)

    def read_result():
        row = db.get(OperationRequest, identity)
        if row is not None:
            if row.request_digest != signature:
                raise ApiError(409, "REPEATED_KEY", "此提交标识已用于另一笔请求")
            if row.result_id is not None:
                return row.result_id, False
        return None

    for attempt in range(3):
        try:
            existing = read_result()
            if existing:
                return existing
            operation = OperationRequest(actor_id=actor_id, scope=scope, key=key, request_digest=signature)
            db.add(operation)
            db.flush()
            operation.result_id = work()
            db.commit()
            return operation.result_id, True
        except IntegrityError:
            db.rollback()
            existing = read_result()
            if existing:
                return existing
            raise
        except OperationalError as error:
            db.rollback()
            if not error.orig.args or error.orig.args[0] not in {1205, 1213}:
                raise
            if attempt == 2:
                raise ApiError(409, "INVENTORY_BUSY", "单据正在处理，请使用原请求重试") from None
        except ApiError:
            db.rollback()
            raise
    raise RuntimeError("Unreachable retry state")
