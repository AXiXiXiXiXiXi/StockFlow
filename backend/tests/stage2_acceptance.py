"""Exercise stage 2 through HTTP against a disposable MySQL instance."""

import os
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from secrets import token_hex, token_urlsafe
import unittest
from uuid import uuid4

from sqlalchemy import create_engine, text

from stage1_acceptance import Client


class StageTwoAcceptance(unittest.TestCase):
    def setUp(self):
        self.username = os.environ["STOCKFLOW_TEST_USERNAME"]
        self.password = os.environ["STOCKFLOW_TEST_PASSWORD"]
        self.admin = self.login(self.username, self.password)
        self.key = token_hex(4)
        self.date = datetime.now(timezone(timedelta(hours=8))).date().isoformat()

    def login(self, username, password):
        client = Client()
        status, response, _ = client.login(username, password)
        self.assertEqual(status, 200, response)
        return client

    def call(self, path, expected=200, body=None, client=None, method=None):
        status, response, _ = (client or self.admin).call(path, body, method)
        self.assertEqual(status, expected, f"{path}: {response}")
        return response.get("data", response.get("error"))

    def operation(self, **data):
        return {"idempotency_key": str(uuid4()), **data}

    def setup_order(self, *, pack_size=20, packages=5, unit_price="80.00"):
        category = self.call("/categories", 201, {"name": "阶段二饮料-" + self.key})
        product_body = {
            "sku": self.key, "name": "验收矿泉水", "category_id": category["id"],
            "base_unit": "瓶", "purchase_unit": "箱", "pack_size": pack_size,
        }
        product = self.call("/products", 201, product_body)
        supplier = self.call("/suppliers", 201, {"code": self.key, "name": "阶段二供应商-" + self.key})
        order = self.call("/purchase/orders", 201, self.operation(
            supplier_id=supplier["id"], business_date=self.date,
            items=[{"product_id": product["id"], "packages": packages, "unit_price": unit_price}],
        ))
        return product, product_body, order

    def confirm(self, order):
        return self.call(f"/purchase/orders/{order['id']}/confirm", body=self.operation(revision=order["revision"]))

    def receipt(self, order, quantity, unit="purchase"):
        return self.operation(
            business_date=self.date, items=[{"order_item_id": order["items"][0]["id"], "quantity": quantity, "unit": unit}],
        )

    def balance(self, sku=None):
        return self.call("/inventory/balances?q=" + (sku or self.key))[0]

    def test_two_receipts_close_returns_correction_and_adjustment(self):
        product, product_body, order = self.setup_order()
        path = f"/purchase/orders/{order['id']}"
        self.assertEqual(order["status"], "draft")
        self.call("/products/" + str(product["id"]), body={**product_body, "pack_size": 24}, method="PUT")
        order = self.confirm(order)
        self.assertEqual(order["items"][0]["pack_size"], 20)
        self.assertEqual(order["items"][0]["ordered_quantity"], 100)

        start = self.receipt(order, 2)
        first = self.call(path + "/receipts", 201, start)
        self.assertEqual(self.call(path + "/receipts", body=start)["id"], first["id"])
        self.assertEqual(first["items"][0]["quantity"], 40)
        self.assertEqual(self.balance()["on_hand"], 40)
        second = self.call(path + "/receipts", 201, self.receipt(order, 1))
        self.assertEqual(second["items"][0]["quantity"], 20)
        current = self.call(path)
        line = current["items"][0]
        self.assertEqual((line["received_quantity"], line["remaining_quantity"]), (60, 40))
        self.assertEqual(self.call(path + "/receipts", 409, self.receipt(order, 3))["code"], "OVER_RECEIPT")
        closed = self.call(path + "/close-remaining", body=self.operation(revision=current["revision"], note="供应商停止供货"))
        self.assertEqual(closed["status"], "closed")
        line = closed["items"][0]
        self.assertEqual((line["ordered_quantity"], line["received_quantity"], line["closed_quantity"]), (100, 60, 40))
        self.call(path + "/receipts", 409, self.receipt(order, 1))

        returned = self.call("/purchase/returns", 201, self.operation(
            receipt_id=first["id"], business_date=self.date, note="退回破损件",
            items=[{"receipt_item_id": first["items"][0]["id"], "quantity": 8}],
        ))
        self.assertEqual(returned["items"][0]["amount"], "32.00")
        too_many = self.call("/purchase/returns", 409, self.operation(
            receipt_id=first["id"], business_date=self.date, note="已超过可退量",
            items=[{"receipt_item_id": first["items"][0]["id"], "quantity": 33}],
        ))
        self.assertEqual(too_many["code"], "OVER_RETURN")
        incompatible = self.call(f"/purchase/receipts/{first['id']}/corrections", 409, self.operation(
            note="该差额会使实收低于累计已退", items=[{"receipt_item_id": first["items"][0]["id"], "quantity_delta": -33}],
        ))
        self.assertEqual(incompatible["code"], "CORRECTION_BELOW_RETURN")
        correction = self.call(f"/purchase/receipts/{second['id']}/corrections", 201, self.operation(
            note="复核实收 18 瓶", items=[{"receipt_item_id": second["items"][0]["id"], "quantity_delta": -2}],
        ))
        self.assertEqual(correction["items"][0]["amount_delta"], "-8.00")
        corrected = self.call(path)
        self.assertEqual(corrected["status"], "closed")
        self.assertEqual(corrected["receipts"][1]["items"][0]["quantity"], 20)
        self.assertEqual(corrected["receipts"][1]["items"][0]["effective_quantity"], 18)
        self.assertEqual(corrected["items"][0]["closed_quantity"], 42)
        self.assertEqual(corrected["items"][0]["received_amount"], "232.00")
        adjustment = self.call("/inventory/adjustments", 201, self.operation(
            business_date=self.date, note="盘亏", items=[{"product_id": product["id"], "quantity_delta": -3}],
        ))
        self.assertEqual(adjustment["status"], "posted")
        ledger = self.call("/inventory/movements?q=" + self.key)
        self.assertEqual([row["quantity_delta"] for row in ledger], [-3, -2, -8, 20, 40])
        self.assertEqual(self.balance()["on_hand"], sum(row["quantity_delta"] for row in ledger))
        self.assertEqual(self.balance()["on_hand"], 47)

    def test_multi_line_return_rolls_back_when_one_product_is_short(self):
        first, product_values, draft = self.setup_order()
        second = self.call("/products", 201, {**product_values, "sku": self.key + "-2"})
        order = self.call(f"/purchase/orders/{draft['id']}", body=self.operation(
            supplier_id=draft["supplier_id"], business_date=self.date, revision=draft["revision"],
            items=[{"product_id": product["id"], "packages": 1, "unit_price": "80.00"} for product in (first, second)],
        ), method="PUT")
        order = self.confirm(order)
        receipt = self.call(f"/purchase/orders/{draft['id']}/receipts", 201, self.operation(
            business_date=self.date,
            items=[{"order_item_id": item["id"], "quantity": 1, "unit": "purchase"} for item in order["items"]],
        ))
        self.call("/inventory/adjustments", 201, self.operation(
            business_date=self.date, note="盘亏", items=[{"product_id": second["id"], "quantity_delta": -19}],
        ))
        error = self.call("/purchase/returns", 409, self.operation(
            receipt_id=receipt["id"], business_date=self.date, note="第二项库存不足",
            items=[{"receipt_item_id": item["id"], "quantity": 2} for item in receipt["items"]],
        ))
        self.assertEqual(error["code"], "STOCK_SHORTAGE")
        rows = {item["product"]["sku"]: item["on_hand"] for item in self.call("/inventory/balances?q=" + self.key)}
        self.assertEqual(rows, {self.key: 20, self.key + "-2": 1})
        actual = self.call(f"/purchase/orders/{draft['id']}")
        self.assertEqual(actual["returns"], [])
        self.assertEqual([item["returned_quantity"] for item in actual["receipts"][0]["items"]], [0, 0])

    def test_small_package_price_rounding_and_concurrent_replay(self):
        _, _, order = self.setup_order(pack_size=3, packages=1, unit_price="1.00")
        order = self.confirm(order)
        path = f"/purchase/orders/{order['id']}/receipts"
        request = self.receipt(order, 1, "base")
        second_client = self.login(self.username, self.password)
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(client.call, path, request) for client in (self.admin, second_client)]
            responses = [entry.result() for entry in jobs]
        self.assertEqual(sorted(status for status, _, _ in responses), [200, 201])
        self.assertEqual(responses[0][1]["data"]["id"], responses[1][1]["data"]["id"])
        self.assertEqual(responses[0][1]["data"]["items"][0]["amount"], "0.33")
        self.assertEqual(self.call(path, 201, self.receipt(order, 1, "base"))["items"][0]["amount"], "0.34")
        self.assertEqual(self.call(path, 201, self.receipt(order, 1, "base"))["items"][0]["amount"], "0.33")
        self.assertEqual(self.balance()["on_hand"], 3)

    def test_permissions_and_concurrent_over_receipt(self):
        _, _, order = self.setup_order()
        order = self.confirm(order)
        password = token_urlsafe(20)
        path = f"/purchase/orders/{order['id']}/receipts"
        clients = []
        for role in ("purchasing", "warehouse"):
            username = f"{self.key}-{role}"
            self.call("/users", 201, {
                "username": username, "display_name": role, "password": password,
                "role_codes": [role], "primary_role_code": role,
            })
            clients.append(self.login(username, password))
        purchasing, warehouse = clients
        self.assertEqual(self.call(path, 403, self.receipt(order, 1), purchasing)["code"], "FORBIDDEN")
        self.call("/purchase/orders", client=warehouse)
        self.call("/purchase/orders", 403, self.operation(
            supplier_id=order["supplier_id"], business_date=self.date, items=[
                {"product_id": order["items"][0]["product_id"], "packages": 1, "unit_price": "1.00"},
            ],
        ), warehouse)
        with ThreadPoolExecutor(max_workers=2) as pool:
            jobs = [pool.submit(client.call, path, self.receipt(order, 3)) for client in (self.admin, warehouse)]
            responses = [entry.result() for entry in jobs]
        self.assertEqual(sorted(status for status, _, _ in responses), [201, 409])
        self.assertEqual(self.balance()["on_hand"], 60)
        self.assertEqual(len(self.call("/inventory/movements?q=" + self.key)), 1)

    @unittest.skipUnless(os.environ.get("DATABASE_URL"), "set DATABASE_URL for the reservation fixture")
    def test_pending_adjustment_with_existing_reservation(self):
        product, _, order = self.setup_order(pack_size=1, packages=11, unit_price="2.00")
        order = self.confirm(order)
        self.call(f"/purchase/orders/{order['id']}/receipts", 201, self.receipt(order, 10, "base"))
        engine = create_engine(os.environ["DATABASE_URL"], hide_parameters=True)
        statement = text("""
            UPDATE inventory_balances AS balance JOIN products AS product ON product.id = balance.product_id
               SET balance.reserved = :qty
             WHERE balance.product_id = :product_id AND product.sku = :sku
        """)
        fixture = {"product_id": product["id"], "sku": self.key}
        # Reserve against this test's own SKU to exercise the stage 3 conflict boundary.
        with engine.begin() as db:
            result = db.execute(statement, {"qty": 8, **fixture})
            self.assertEqual(result.rowcount, 1, "DATABASE_URL must point to the test API's isolated database")
        try:
            document = self.call("/inventory/adjustments", 201, self.operation(
                business_date=self.date, note="实盘 7 瓶，小于承诺的 8 瓶",
                items=[{"product_id": product["id"], "quantity_delta": -3}],
            ))
            self.assertEqual(document["status"], "pending")
            self.assertEqual(self.balance()["pending_adjustment_id"], document["id"])
            self.assertEqual(self.balance()["on_hand"], 10)
            path = f"/inventory/adjustments/{document['id']}/post"
            self.call(path, 409, method="POST")
            self.call(f"/purchase/orders/{order['id']}/receipts", 201, self.receipt(order, 1, "base"))
            self.assertEqual(self.call(path, method="POST")["status"], "posted")
            self.assertEqual(self.call(path, method="POST")["status"], "posted")
            self.assertIsNone(self.balance()["pending_adjustment_id"])
            self.assertEqual(self.balance()["on_hand"], 8)
        finally:
            with engine.begin() as db:
                db.execute(statement, {"qty": 0, **fixture})
            engine.dispose()


if __name__ == "__main__":
    unittest.main(verbosity=2)
