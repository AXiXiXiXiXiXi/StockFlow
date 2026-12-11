from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from sqlalchemy import text
from sqlalchemy.exc import SQLAlchemyError
from starlette.exceptions import HTTPException

from app.api import auth, catalog, internal_issues, inventory, product_requests, purchase, reports, sales, workspace
from app.api.common import ApiError, Database, payload

app = FastAPI(title="StockFlow", version="0.1.0")
for module in (auth, catalog, internal_issues, inventory, product_requests, purchase, sales, reports, workspace):
    app.include_router(module.router, prefix="/api/v1")


def error_response(status: int, code: str, message: str, details=None):
    return JSONResponse(status_code=status, content={
        "error": {"code": code, "message": message, "details": details},
    })


@app.exception_handler(ApiError)
async def business_error(request: Request, error: ApiError):
    return error_response(error.status, error.code, error.message, error.details)


@app.exception_handler(RequestValidationError)
async def validation_error(request: Request, error: RequestValidationError):
    details = [
        {"field": ".".join(map(str, item["loc"])), "message": item["msg"]}
        for item in error.errors()
    ]
    return error_response(422, "VALIDATION_ERROR", "请检查输入内容", details)


@app.exception_handler(HTTPException)
async def http_error(request: Request, error: HTTPException):
    messages = {404: "请求的接口不存在", 405: "此接口不支持该请求方法"}
    return error_response(error.status_code, "HTTP_ERROR", messages.get(error.status_code, "请求失败"))


@app.middleware("http")
async def prevent_caching(request: Request, call_next):
    response = await call_next(request)
    if request.url.path.startswith("/api/"):
        response.headers["Cache-Control"] = "no-store"
    response.headers["X-Content-Type-Options"] = "nosniff"
    return response


@app.get("/api/v1/health")
def health(db: Database):
    try:
        db.execute(text("SELECT 1"))
    except SQLAlchemyError:
        raise ApiError(503, "DATABASE_UNAVAILABLE", "数据库暂不可用") from None
    return payload({"status": "ok"})
