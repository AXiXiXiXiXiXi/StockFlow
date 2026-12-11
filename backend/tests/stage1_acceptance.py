"""Run phase 1 checks against a running API and a disposable MySQL database."""

import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from http.cookiejar import CookieJar
from secrets import token_hex, token_urlsafe
from urllib.error import HTTPError
from urllib.parse import urlencode, urlsplit
from urllib.request import HTTPCookieProcessor, Request, build_opener
from uuid import uuid4


class Client:
    def __init__(self):
        self.base = os.environ.get("STOCKFLOW_TEST_API", "http://127.0.0.1:8000/api/v1")
        self.origin = os.environ.get("STOCKFLOW_TEST_ORIGIN", "http://localhost:5173")
        if urlsplit(self.base).hostname not in {"127.0.0.1", "localhost", "::1"}:
            raise ValueError("Run acceptance against a local test instance")
        self.opener = build_opener(HTTPCookieProcessor(CookieJar()))
        self.csrf_token = None

    def call(self, path, body=None, method=None, *, csrf=True, origin=None):
        method = method or ("POST" if body is not None else "GET")
        headers = {"Origin": origin or self.origin, "Accept": "application/json"}
        if self.csrf_token and csrf:
            headers["X-CSRF-Token"] = self.csrf_token
        if body is not None:
            headers["Content-Type"] = "application/json"
        request = Request(
            self.base + path, data=json.dumps(body).encode("utf-8") if body is not None else None,
            method=method, headers=headers,
        )
        try:
            response = self.opener.open(request, timeout=15)
        except HTTPError as error:
            response = error
        with response:
            return response.status, json.load(response), response.headers

    def login(self, username, password):
        status, response, headers = self.call("/auth/login", {"username": username, "password": password})
        if status == 200:
            self.csrf_token = response["data"]["csrf_token"]
        return status, response, headers


class StageOneAcceptance(unittest.TestCase):
    def setUp(self):
        self.prefix = token_hex(4)
        self.password = token_urlsafe(21)
        self.admin = Client()
        status, response, headers = self.admin.login(
            os.environ["STOCKFLOW_TEST_USERNAME"], os.environ["STOCKFLOW_TEST_PASSWORD"],
        )
        self.assertEqual(status, 200, response)
        self.assertIn("HttpOnly", headers["Set-Cookie"])
        self.assertIn("SameSite=lax", headers["Set-Cookie"])
        self.assertEqual(response["data"]["user"]["primary_role_code"], "admin")

    def request(self, client, path, expected=200, **kwargs):
        status, response, _ = client.call(path, **kwargs)
        self.assertEqual(status, expected, f"{path}: {response}")
        return response

    def create(self, path, body, client=None):
        return self.request(client or self.admin, path, 201, body=body)["data"]

    def staff(self, role):
        username = f"{self.prefix}-{role}"
        body = {
            "username": username, "password": self.password, "display_name": f"验收{role}",
            "role_codes": [role], "primary_role_code": role, "active": True,
        }
        user = self.create("/users", body)
        client = Client()
        status, response, _ = client.login(username, self.password)
        self.assertEqual(status, 200, response)
        self.assertEqual(response["data"]["user"]["primary_role_code"], role)
        return user, client

    def products(self, count=2):
        category = self.create("/categories", {"name": f"阶段验收饮料-{self.prefix}"})
        values = []
        for index in range(count):
            body = {
                "sku": f"{self.prefix}-{index}", "name": f"验收饮料 {index}",
                "category_id": category["id"], "base_unit": "瓶", "purchase_unit": "箱",
                "pack_size": 24, "low_stock_threshold": 5,
            }
            values.append(self.create("/products", body))
        return values

    def opening(self, products, quantities):
        return {
            "idempotency_key": str(uuid4()), "note": f"验收开账-{self.prefix}",
            "business_date": datetime.now(timezone(timedelta(hours=8))).date().isoformat(),
            "items": [
                {"product_id": product["id"], "quantity": quantity}
                for product, quantity in zip(products, quantities, strict=True)
            ],
        }

    def test_auth_role_permissions_and_session_revocation(self):
        self.request(Client(), "/inventory/balances", 401)
        role_data = self.request(self.admin, "/roles")["data"]
        self.assertEqual({role["code"] for role in role_data}, {"admin", "purchasing", "sales", "warehouse"})
        user, sales = self.staff("sales")
        self.request(sales, "/products")
        self.request(sales, "/suppliers", 403)
        self.request(sales, "/inventory/adjustments/opening", 403, body=self.opening([{"id": 1}], [5]))
        self.request(sales, "/categories", 403, body={"name": "不得创建"})
        self.request(self.admin, "/categories", 403, body={"name": "缺少 CSRF"}, csrf=False)
        self.request(self.admin, "/categories", 403, body={"name": "来源无效"}, origin="http://invalid.local")
        self.request(
            self.admin, f"/users/{user['id']}", method="PUT",
            body={"display_name": user["display_name"], "role_codes": ["sales"], "primary_role_code": "sales", "active": False},
        )
        self.request(sales, "/auth/me", 401)
        self.request(sales, "/products", 401)
        self.assertEqual(sales.login(user["username"], self.password)[0], 401)

        self.request(self.admin, "/auth/logout", method="POST")
        self.request(self.admin, "/auth/me", 401)

    def test_catalog_pagination_and_warehouse_permissions(self):
        products = self.products()
        _, purchasing = self.staff("purchasing")
        _, warehouse = self.staff("warehouse")
        supplier = self.create("/suppliers", {
            "code": self.prefix, "name": "验收供应商", "contact_name": "联系人",
        }, purchasing)
        updated = self.request(
            purchasing, f"/suppliers/{supplier['id']}", method="PUT",
            body={"code": self.prefix, "name": "验收供应商", "active": False},
        )["data"]
        self.assertFalse(updated["active"])
        self.request(warehouse, "/suppliers", 403)
        self.request(warehouse, "/products", 403, body={
            "sku": self.prefix, "name": "不得创建", "category_id": products[0]["category_id"],
            "base_unit": "瓶", "purchase_unit": "箱", "pack_size": 24,
        })
        query = urlencode({"q": self.prefix, "page_size": 1})
        first_page = self.request(self.admin, "/products?" + query)
        second_page = self.request(self.admin, "/products?" + query + "&page=2")
        self.assertEqual(first_page["pagination"]["total"], 2)
        self.assertNotEqual(first_page["data"][0]["id"], second_page["data"][0]["id"])
        self.assertEqual(first_page["data"][0]["pack_size"], 24)

    def test_opening_ledger_rollback_replay_and_audit(self):
        products = self.products()
        operator, warehouse = self.staff("warehouse")
        invalid = self.opening([products[0], {"id": 2**40}], [48, 12])
        failure = self.request(warehouse, "/inventory/adjustments/opening", 409, body=invalid)
        self.assertEqual(failure["error"]["code"], "PRODUCT_UNAVAILABLE")
        snapshot = self.request(warehouse, "/inventory/balances?q=" + self.prefix)["data"]
        self.assertTrue(all(row["on_hand"] == 0 and row["opened_at"] is None for row in snapshot))

        posting = self.opening(products, [48, 12])
        document = self.create("/inventory/adjustments/opening", posting, warehouse)
        replay = self.request(warehouse, "/inventory/adjustments/opening", body=posting)["data"]
        self.assertEqual(replay["id"], document["id"])
        changed = {**posting, "note": "完全不同的入账依据"}
        self.assertEqual(
            self.request(warehouse, "/inventory/adjustments/opening", 409, body=changed)["error"]["code"],
            "REPEATED_KEY",
        )
        duplicate = self.opening([products[0]], [3])
        self.assertEqual(
            self.request(warehouse, "/inventory/adjustments/opening", 409, body=duplicate)["error"]["code"],
            "ALREADY_OPENED",
        )
        balances = self.request(warehouse, "/inventory/balances?q=" + self.prefix)["data"]
        movements = self.request(warehouse, "/inventory/movements?q=" + self.prefix)["data"]
        self.assertEqual(len(movements), 2)
        for balance in balances:
            linked = [row for row in movements if row["product_id"] == balance["product_id"]]
            self.assertEqual(sum(row["quantity_delta"] for row in linked), balance["on_hand"])
            self.assertEqual(sum(row["reserved_delta"] for row in linked), balance["reserved"])
            self.assertEqual(balance["available"], balance["on_hand"])
            self.assertEqual(linked[0]["adjustment_id"], document["id"])
        self.assertEqual({row["on_hand"] for row in balances}, {48, 12})
        log = self.request(self.admin, "/audit-logs?action=inventory.opening")["data"]
        self.assertTrue(any(row["target_id"] == document["id"] and row["actor_id"] == operator["id"] for row in log))

        readback = self.request(warehouse, f"/inventory/adjustments/{document['id']}")["data"]
        self.assertEqual(readback["note"], posting["note"])
        self.assertEqual(len(readback["items"]), 2)

    def test_concurrent_opening_only_posts_once(self):
        [product] = self.products(1)
        user, first = self.staff("warehouse")
        second = Client()
        self.assertEqual(second.login(user["username"], self.password)[0], 200)
        with ThreadPoolExecutor(max_workers=2) as pool:
            operations = [
                pool.submit(client.call, "/inventory/adjustments/opening", self.opening([product], [quantity]))
                for client, quantity in ((first, 24), (second, 48))
            ]
            outcomes = [operation.result() for operation in operations]
        self.assertEqual(sorted(status for status, _, _ in outcomes), [201, 409], outcomes)
        history = self.request(first, f"/inventory/movements?product_id={product['id']}")["data"]
        self.assertEqual(len(history), 1)
        self.assertIn(history[0]["quantity_delta"], {24, 48})


if __name__ == "__main__":
    unittest.main(verbosity=2)
