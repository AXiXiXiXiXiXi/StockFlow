"""Verify product requests through HTTP against an isolated MySQL instance."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from secrets import token_hex, token_urlsafe
from threading import Barrier
from uuid import uuid4

from stage1_acceptance import Client


class ProductRequestsAcceptance(unittest.TestCase):
    def setUp(self):
        self.key = token_hex(4)
        self.username = os.environ["STOCKFLOW_TEST_USERNAME"]
        self.password = os.environ["STOCKFLOW_TEST_PASSWORD"]
        self.admin = self.login(self.username, self.password)
        self.buyer = self.staff("purchasing")
        self.date = datetime.now(timezone(timedelta(hours=8))).date().isoformat()
        self.category = self.call(self.admin, "/categories", 201, {"name": f"新品验收 {self.key}"})
        self.details = {
            "sku": f"NEW-{self.key}", "name": "验收瓶装饮料", "category_id": self.category["id"],
            "base_unit": "瓶", "purchase_unit": "箱", "pack_size": 24, "low_stock_threshold": 5,
        }

    def login(self, username, password):
        client = Client()
        status, _, _ = client.login(username, password)
        self.assertEqual(status, 200)
        return client

    def call(self, client, path, expected=200, body=None, method=None):
        status, payload, _ = client.call(path, body=body, method=method)
        self.assertEqual(status, expected, f"{path}: {payload}")
        return payload.get("data", payload.get("error"))

    def staff(self, *roles):
        username = f"{self.key}-{token_hex(3)}"
        password = token_urlsafe(24)
        self.call(self.admin, "/users", 201, {
            "username": username, "display_name": username, "password": password,
            "role_codes": roles, "primary_role_code": roles[0],
        })
        return self.login(username, password)

    @staticmethod
    def action(**fields):
        return {**fields, "idempotency_key": str(uuid4())}

    def create(self, buyer=None, **overrides):
        return self.call(buyer or self.buyer, "/product-requests", 201, self.action(**(self.details | overrides)))

    def lookup(self, endpoint="/products"):
        return self.call(self.admin, endpoint + "?q=" + self.details["sku"])

    def test_roles_return_resubmit_approve_and_pack_conversion(self):
        second_buyer = self.staff("purchasing")
        seller = self.staff("sales")
        warehouse = self.staff("warehouse")
        self.call(self.buyer, "/products", 403, self.details)
        for blocked in (seller, warehouse):
            self.call(blocked, "/product-requests", 403)
            self.call(blocked, "/product-requests", 403, self.action(**self.details))

        request = self.create(pack_size=12)
        path = f"/product-requests/{request['id']}"
        self.assertEqual(request["status"], "pending")
        self.assertEqual(self.call(self.buyer, path)["status"], "pending")
        self.assertEqual(self.call(second_buyer, "/product-requests"), [])
        self.call(second_buyer, path, 404)
        self.call(self.buyer, path + "/approve", 403, self.action(revision=request["revision"]))
        self.call(self.buyer, path + "/return", 403, self.action(revision=request["revision"], note="越权"))
        self.call(self.buyer, path, 409, self.action(**self.details, revision=request["revision"]), "PUT")
        self.assertEqual(self.lookup(), [])
        self.assertEqual(self.lookup("/inventory/balances"), [])
        admin_queue = next(q for q in self.call(self.admin, "/workspace")["queues"] if q["key"] == "pending_product_requests")
        self.assertGreater(admin_queue["count"], 0)
        self.assertNotIn("pending_product_requests", {q["key"] for q in self.call(self.buyer, "/workspace")["queues"]})

        self.call(self.admin, path + "/return", 422, self.action(revision=request["revision"], note=" "))
        returned = self.call(self.admin, path + "/return", body=self.action(revision=request["revision"], note="每箱应为 24 瓶"))
        self.assertEqual(self.call(self.buyer, path)["review_note"], "每箱应为 24 瓶")
        resubmission = self.action(**self.details, revision=returned["revision"])
        self.call(second_buyer, path, 404, resubmission, "PUT")
        updated = self.call(self.buyer, path, body=resubmission, method="PUT")
        self.assertEqual((updated["status"], updated["pack_size"]), ("pending", 24))
        self.assertEqual(self.call(self.buyer, path, body=resubmission, method="PUT")["revision"], updated["revision"])
        self.call(self.admin, path + "/approve", 409, self.action(revision=request["revision"]))
        self.assertEqual(self.lookup(), [])

        approval = self.action(revision=updated["revision"])
        approved = self.call(self.admin, path + "/approve", body=approval)
        self.assertEqual(approved["status"], "approved")
        self.assertEqual(self.call(self.admin, path + "/approve", body=approval)["product_id"], approved["product_id"])
        [product] = self.lookup()
        self.assertEqual((product["id"], product["active"], product["pack_size"]), (approved["product_id"], True, 24))
        [balance] = self.lookup("/inventory/balances")
        self.assertEqual((balance["on_hand"], balance["reserved"]), (0, 0))

        supplier = self.call(self.buyer, "/suppliers", 201, {"code": self.key, "name": "新品验收供货商"})
        purchase = self.call(self.buyer, "/purchase/orders", 201, self.action(
            supplier_id=supplier["id"], business_date=self.date,
            items=[{"product_id": product["id"], "packages": 2, "unit_price": "49.00"}],
        ))
        self.assertEqual(purchase["items"][0]["ordered_quantity"], 48)
        purchase_path = f"/purchase/orders/{purchase['id']}"
        self.call(self.buyer, purchase_path + "/confirm", body=self.action(revision=purchase["revision"]))
        self.call(warehouse, purchase_path + "/receipts", 201, self.action(
            business_date=self.date,
            items=[{"order_item_id": purchase["items"][0]["id"], "quantity": 2, "unit": "purchase"}],
        ))
        self.assertEqual(self.lookup("/inventory/balances")[0]["on_hand"], 48)
        sale = self.call(seller, "/sales/orders", 201, self.action(
            business_date=self.date, items=[{"product_id": product["id"], "quantity": 3, "unit_price": "3.00"}],
        ))
        self.call(seller, f"/sales/orders/{sale['id']}/confirm", body=self.action(revision=sale["revision"]))
        self.assertEqual(self.lookup("/inventory/balances")[0]["available"], 45)

    def test_duplicate_requests_and_concurrent_approvals(self):
        second_buyer = self.staff("purchasing")
        start = Barrier(2, timeout=8)

        def race(client, path, body):
            start.wait()
            return client.call(path, body)[:2]

        with ThreadPoolExecutor(max_workers=2) as pool:
            winner = pool.submit(race, self.buyer, "/product-requests", self.action(**self.details))
            other = pool.submit(race, second_buyer, "/product-requests", self.action(**self.details))
            results = [winner.result(), other.result()]
        self.assertEqual(sorted(status for status, _ in results), [201, 409])
        self.assertEqual(next(body["error"]["code"] for status, body in results if status == 409), "SKU_PENDING")
        request = next(body["data"] for status, body in results if status == 201)
        path = f"/product-requests/{request['id']}/approve"
        second_admin = self.login(self.username, self.password)
        with ThreadPoolExecutor(max_workers=2) as pool:
            results = [pool.submit(race, operator, path, self.action(revision=request["revision"]))
                       for operator in (self.admin, second_admin)]
            reviews = [result.result() for result in results]
        self.assertEqual(sorted(status for status, _ in reviews), [200, 409])
        self.assertEqual(len(self.lookup()), 1)
        self.assertEqual(len(self.lookup("/inventory/balances")), 1)

    def test_validation_and_conflicts_with_catalog(self):
        path = "/product-requests"
        for changes in ({"pack_size": 0}, {"pack_size": 1.5}, {"purchase_unit": "瓶", "pack_size": 2}):
            self.call(self.buyer, path, 422, self.action(**(self.details | changes)))
        self.call(self.buyer, path, 422, self.action(**{k: v for k, v in self.details.items() if k != "pack_size"}))
        self.call(self.buyer, path, 409, self.action(**(self.details | {"category_id": 999_999_999})))

        combined_role = self.staff("purchasing", "admin")
        request = self.create(combined_role)
        approval_path = f"{path}/{request['id']}/approve"
        self.call(combined_role, approval_path, 403, self.action(revision=request["revision"]))
        self.call(self.admin, "/products", 201, {**self.details, "active": False})
        conflict = self.call(self.buyer, path, 409, self.action(**(self.details | {"sku": self.details["sku"].lower()})))
        self.assertEqual(conflict["code"], "SKU_EXISTS")
        conflict = self.call(self.admin, approval_path, 409, self.action(revision=request["revision"]))
        self.assertEqual(conflict["code"], "SKU_EXISTS")
        unchanged = self.call(self.admin, f"{path}/{request['id']}")
        self.assertEqual((unchanged["status"], unchanged["product_id"]), ("pending", None))
        self.assertEqual(len(self.lookup()), 1)

    def test_new_category_is_created_with_approved_product(self):
        category = f"申请分类 {self.key}"
        original = f"待修改分类 {self.key}"
        data = self.details | {"category_id": None, "proposed_category_name": original}
        self.call(self.buyer, "/categories", 403, {"name": category})
        self.call(self.buyer, "/product-requests", 422, self.action(**(data | {"category_id": self.category["id"]})))
        self.call(self.buyer, "/product-requests", 422, self.action(**(data | {"proposed_category_name": None})))
        request = self.call(self.buyer, "/product-requests", 201, self.action(**data))
        self.assertEqual((request["category_id"], request["category_name"]), (None, original))
        self.assertEqual(self.call(self.admin, "/categories?q=" + self.key), [self.category])
        self.assertEqual(self.lookup(), [])
        path = f"/product-requests/{request['id']}"
        returned = self.call(self.admin, path + "/return", body=self.action(revision=request["revision"], note="请更正分类名称"))
        updated = self.call(self.buyer, path, body=self.action(
            **(data | {"proposed_category_name": " " + category + " "}), revision=returned["revision"],
        ), method="PUT")
        self.assertEqual(updated["proposed_category_name"], category)
        self.assertEqual(self.call(self.admin, "/categories?q=" + self.key), [self.category])
        approved = self.call(self.admin, path + "/approve", body=self.action(revision=updated["revision"]))
        categories = self.call(self.admin, "/categories?q=" + self.key)
        self.assertEqual({entry["name"] for entry in categories}, {category, self.category["name"]})
        [product] = self.lookup()
        self.assertEqual((product["category_id"], product["category"]["name"], product["active"]),
                         (approved["category_id"], category, True))

    def test_same_proposed_category_shared_by_concurrent_approvals(self):
        category = "Proposed " + self.key
        first = self.create(category_id=None, proposed_category_name=category)
        second = self.create(sku=self.details["sku"] + "-2", category_id=None, proposed_category_name=category.lower())
        start = Barrier(2, timeout=8)

        def approve(operator, request):
            start.wait()
            return self.call(operator, f"/product-requests/{request['id']}/approve",
                             body=self.action(revision=request["revision"]))

        second_admin = self.login(self.username, self.password)
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(approve, operator, request) for operator, request in
                    ((self.admin, first), (second_admin, second))]
            approved = [job.result() for job in jobs]
        [formal] = self.call(self.admin, "/categories?q=Proposed%20" + self.key)
        self.assertTrue(formal["active"])
        self.assertEqual({row["category_id"] for row in approved}, {formal["id"]})
        self.assertEqual({row["category_id"] for row in self.lookup()}, {formal["id"]})
        error = self.call(self.buyer, "/product-requests", 409, self.action(**(self.details | {
            "sku": self.details["sku"] + "-3", "category_id": None, "proposed_category_name": category,
        })))
        self.assertEqual(error["code"], "CATEGORY_EXISTS")

    def test_inactive_category_conflict_keeps_application_pending(self):
        category = "Inactive " + self.key
        request = self.create(category_id=None, proposed_category_name=category)
        formal = self.call(self.admin, "/categories", 201, {"name": category, "active": False})
        path = f"/product-requests/{request['id']}"
        error = self.call(self.admin, path + "/approve", 409, self.action(revision=request["revision"]))
        self.assertEqual(error["code"], "CATEGORY_INACTIVE")
        self.assertEqual(self.call(self.buyer, path)["status"], "pending")
        self.assertEqual(self.call(self.admin, "/categories?q=Inactive%20" + self.key), [formal])
        self.assertEqual(self.lookup(), [])


if __name__ == "__main__":
    unittest.main(verbosity=2)
