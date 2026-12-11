"""Run a real StockFlow pilot from purchase through sales and reporting over HTTPS."""

import argparse
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from http.cookiejar import CookieJar
import ipaddress
import json
from pathlib import Path
from secrets import token_hex, token_urlsafe
import ssl
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, HTTPSHandler, ProxyHandler, Request, build_opener
from uuid import uuid4


class Client:
    def __init__(self, origin, ca):
        self.origin = origin
        self.csrf = ""
        context = ssl.create_default_context(cafile=str(ca))
        self.opener = build_opener(ProxyHandler({}), HTTPSHandler(context=context), HTTPCookieProcessor(CookieJar()))

    def call(self, path, *, body=None, expected=200, origin=None):
        headers = {
            "Origin": origin or self.origin, "Accept": "application/json", "X-CSRF-Token": self.csrf,
        }
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(
            self.origin + "/api/v1" + path, data=json.dumps(body).encode() if body is not None else None, headers=headers,
        )
        try:
            response = self.opener.open(request, timeout=15)
        except HTTPError as error:
            response = error
        with response:
            if response.status != expected:
                code = json.load(response).get("error", {}).get("code", "unknown")
                raise AssertionError(f"{path} returned {response.status}, expected {expected} ({code})")
            return json.load(response), response.headers

    def get(self, path):
        data, _ = self.call(path)
        return data["data"]

    def post(self, path, expected=201, **body):
        data, _ = self.call(path, body=body, expected=expected)
        return data["data"]

    def login(self, username, password):
        data, headers = self.call("/auth/login", body={"username": username, "password": password})
        cookie = headers.get("Set-Cookie", "").lower()
        assert all(attribute in cookie for attribute in ("secure", "httponly", "samesite=lax"))
        assert headers.get("Cache-Control") == "no-store"
        self.csrf = data["data"]["csrf_token"]
        return data["data"]["user"]


def operation(**values):
    return {"idempotency_key": str(uuid4()), **values}


def trial(origin: str, ca: Path, credentials: dict) -> dict:
    address = urlsplit(origin)
    if address.scheme != "https" or not ipaddress.IPv4Address(address.hostname).is_private:
        raise ValueError("Use a private IPv4 HTTPS pilot address")
    if credentials["username"] != "stage5_pilot_admin":
        raise ValueError("This write test requires the isolated pilot administrator")
    admin = Client(origin, ca)
    assert admin.get("/health") == {"status": "ok"}
    account = admin.login(credentials["username"], credentials["password"])
    assert account["username"] == "stage5_pilot_admin" and account["primary_role_code"] == "admin"
    admin.call("/categories", body={"name": "来源校验"}, expected=403, origin="http://invalid.local")
    key = token_hex(4)
    category = admin.post("/categories", name="阶段五演练-" + key)
    product = admin.post(
        "/products", sku="PILOT-" + key, name="试运行瓶装饮料", category_id=category["id"],
        base_unit="瓶", purchase_unit="箱", pack_size=20, low_stock_threshold=10,
    )

    def staff(role):
        username = f"test-{role}-{key}"
        password = token_urlsafe(24)
        admin.post("/users", username=username, password=password, display_name="试运行-" + role,
                   role_codes=[role], primary_role_code=role)
        client = Client(origin, ca)
        assert client.login(username, password)["primary_role_code"] == role
        assert client.get("/workspace")["role"] == role
        client.call("/reports/overview", expected=403)
        return client

    buyer, warehouse, sales = (staff(role) for role in ("purchasing", "warehouse", "sales"))
    reference = datetime.now(timezone(timedelta(hours=8))).date()
    for offset in range(2, 120, 3):
        days = [(reference - timedelta(days=offset + 2 - position)).isoformat() for position in range(3)]
        query = urlencode({"date_from": days[0], "date_to": days[-1]})
        page, _ = admin.call("/reports/transactions?" + query)
        if not page["pagination"]["total"]:
            break
    else:
        raise AssertionError("No empty reporting period in the pilot database")
    first, second, returned_on = days
    supplier = buyer.post("/suppliers", code="PILOT-" + key, name="试运行供货商")
    po = buyer.post("/purchase/orders", **operation(
        supplier_id=supplier["id"], business_date=first,
        items=[{"product_id": product["id"], "packages": 5, "unit_price": "80.00"}],
    ))
    purchase_path = f"/purchase/orders/{po['id']}"
    po = buyer.post(purchase_path + "/confirm", 200, **operation(revision=po["revision"]))
    first_receipt = warehouse.post(purchase_path + "/receipts", **operation(
        business_date=first, items=[{"order_item_id": po["items"][0]["id"], "quantity": 2, "unit": "purchase"}],
    ))
    warehouse.post(purchase_path + "/receipts", **operation(
        business_date=second, items=[{"order_item_id": po["items"][0]["id"], "quantity": 1, "unit": "purchase"}],
    ))
    po = buyer.get(purchase_path)
    buyer.post(purchase_path + "/close-remaining", 200, **operation(revision=po["revision"], note="供应商停止补货"))

    order = sales.post("/sales/orders", **operation(
        business_date=first, customer_name="试运行客户",
        items=[{"product_id": product["id"], "quantity": 12, "unit_price": "10.00"}],
    ))
    sales_path = f"/sales/orders/{order['id']}"
    order = sales.post(sales_path + "/confirm", 200, **operation(revision=order["revision"]))
    first_shipment = warehouse.post(sales_path + "/shipments", **operation(
        business_date=first, items=[{"order_item_id": order["items"][0]["id"], "quantity": 6}],
    ))
    second_shipment = warehouse.post(sales_path + "/shipments", **operation(
        business_date=second, items=[{"order_item_id": order["items"][0]["id"], "quantity": 4}],
    ))
    warehouse.post("/purchase/returns", **operation(
        receipt_id=first_receipt["id"], business_date=returned_on, note="退回四瓶",
        items=[{"receipt_item_id": first_receipt["items"][0]["id"], "quantity": 4}],
    ))
    warehouse.post("/sales/returns", **operation(
        shipment_id=first_shipment["id"], business_date=returned_on, note="客户退回二瓶",
        items=[{"shipment_item_id": first_shipment["items"][0]["id"], "quantity": 2,
                "restocked_quantity": 1, "damage_reason": "包装破损"}],
    ))
    warehouse.post(f"/purchase/receipts/{first_receipt['id']}/corrections", **operation(
        note="实收少二瓶", items=[{"receipt_item_id": first_receipt["items"][0]["id"], "quantity_delta": -2}],
    ))
    warehouse.post(f"/sales/shipments/{second_shipment['id']}/corrections", **operation(
        note="实发少一瓶", items=[{"shipment_item_id": second_shipment["items"][0]["id"], "quantity_delta": -1}],
    ))
    order = sales.get(sales_path)
    sales.post(sales_path + "/close-remaining", 200, **operation(revision=order["revision"], note="客户取消余量"))

    report = admin.get("/reports/overview?" + query)
    result = report["totals"]
    assert (result["net_sales_quantity"], result["net_sales_amount"], result["net_purchase_amount"]) == (7, "70.00", "216.00")
    detail = report["transactions"]["data"]
    assert report["transactions"]["pagination"]["total"] == len(detail) == 8
    for day in report["daily"]:
        rows = [row for row in detail if row["business_date"] == day["business_date"]]
        assert day["net_sales_quantity"] == sum(row["net_sales_quantity"] for row in rows)
        for field in ("net_sales_amount", "net_purchase_amount"):
            assert Decimal(day[field]) == sum(Decimal(row[field]) for row in rows)
    balance = warehouse.get("/inventory/balances?q=" + product["sku"])[0]
    ledger = warehouse.get("/inventory/movements?product_id=" + str(product["id"]))
    assert (balance["on_hand"], balance["reserved"], balance["available"]) == (46, 0, 46)
    assert sum(entry["quantity_delta"] for entry in ledger) == balance["on_hand"]
    assert sum(entry["reserved_delta"] for entry in ledger) == balance["reserved"]
    for action, document_id in (("purchase.close", po["id"]), ("sales.close", order["id"])):
        assert any(row["target_id"] == document_id for row in admin.get("/audit-logs?action=" + action))
    return {
        "business_dates": days, "purchase_id": po["id"], "sale_id": order["id"], "product_id": product["id"],
        "product_sku": product["sku"], "on_hand": balance["on_hand"], "reserved": balance["reserved"],
        "ledger_rows": len(ledger), "detail_rows": len(detail), "report": result,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--origin", required=True)
    parser.add_argument("--ca", required=True, type=Path)
    parser.add_argument("--credentials", required=True, type=Path)
    parser.add_argument("--evidence", required=True, type=Path)
    args = parser.parse_args()
    credentials = json.loads(args.credentials.read_text(encoding="utf-8"))
    evidence = trial(args.origin.rstrip("/"), args.ca, credentials)
    args.evidence.write_text(json.dumps(evidence, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print("Verified HTTPS pilot, role controls, purchase, sales, returns, corrections, balances, movements and reports.")


if __name__ == "__main__":
    main()
