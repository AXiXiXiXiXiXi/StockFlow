"""Exercise sales and reservations through HTTP against a disposable MySQL database."""

import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from secrets import token_hex, token_urlsafe
from threading import Barrier
from uuid import uuid4

from stage1_acceptance import Client


class StageThreeAcceptance(unittest.TestCase):
    def setUp(self):
        self.username = os.environ["STOCKFLOW_TEST_USERNAME"]
        self.password = os.environ["STOCKFLOW_TEST_PASSWORD"]
        self.admin = self.login(self.username, self.password)
        self.key = token_hex(4)
        self.date = datetime.now(timezone(timedelta(hours=8))).date().isoformat()

    def login(self, username, password):
        client = Client()
        status, result, _ = client.login(username, password)
        self.assertEqual(status, 200, result)
        return client

    def call(self, path, expected=200, body=None, client=None, method=None):
        status, response, _ = (client or self.admin).call(path, body, method)
        self.assertEqual(status, expected, f"{path}: {response}")
        return response.get("data", response.get("error"))

    def operation(self, **values):
        return {"idempotency_key": str(uuid4()), **values}

    def staff(self, role):
        username = f"{self.key}-{role}"
        password = token_urlsafe(20)
        self.call("/users", 201, {
            "username": username, "display_name": role, "password": password,
            "role_codes": [role], "primary_role_code": role,
        })
        return self.login(username, password)

    def stocks(self, *quantities):
        category = self.call("/categories", 201, {"name": "阶段三验收-" + self.key})
        products = [
            self.call("/products", 201, {
                "sku": f"{self.key}-{index}", "name": f"销售验收商品 {index}",
                "category_id": category["id"], "base_unit": "瓶", "purchase_unit": "箱", "pack_size": 20,
            })
            for index in range(len(quantities))
        ]
        items = [
            {"product_id": product["id"], "quantity": quantity}
            for product, quantity in zip(products, quantities, strict=True) if quantity
        ]
        if items:
            self.call("/inventory/adjustments/opening", 201, self.operation(
                business_date=self.date, note="阶段三验收期初", items=items,
            ))
        return products

    def new_order(self, *lines, client=None):
        return self.call("/sales/orders", 201, self.order_body(*lines), client)

    def order_body(self, *lines, **fields):
        return self.operation(
            customer_name="客户-" + self.key, business_date=self.date,
            items=[
                {"product_id": product["id"], "quantity": quantity, "unit_price": "4.50"}
                for product, quantity in lines
            ], **fields,
        )

    def confirm(self, order, client=None, expected=200, body=None):
        return self.call(self.path(order) + "/confirm", expected, body or self.operation(revision=order["revision"]), client)

    @staticmethod
    def path(order):
        return f"/sales/orders/{order['id']}"

    def ship_body(self, order, quantity):
        return self.operation(business_date=self.date, items=[{
            "order_item_id": order["items"][0]["id"], "quantity": quantity,
        }])

    def return_body(self, shipment, quantity, restocked):
        return self.operation(shipment_id=shipment["id"], business_date=self.date, note="验收退货", items=[{
            "shipment_item_id": shipment["items"][0]["id"], "quantity": quantity,
            "restocked_quantity": restocked, "damage_reason": "包装破损" if quantity > restocked else "",
        }])

    def correction(self, shipment, delta, expected=201):
        return self.call(f"/sales/shipments/{shipment['id']}/corrections", expected, self.operation(
            note="复核实际发出数量",
            items=[{"shipment_item_id": shipment["items"][0]["id"], "quantity_delta": delta}],
        ))

    def balance(self, product):
        return self.call("/inventory/balances?q=" + product["sku"])[0]

    def amounts(self, product):
        snapshot = self.balance(product)
        return snapshot["on_hand"], snapshot["reserved"], snapshot["available"]

    def history(self, product):
        return self.call(f"/inventory/movements?product_id={product['id']}&page_size=100")

    def assert_reconciled(self, product):
        ledger = list(reversed(self.history(product)))
        physical = reserved = 0
        for row in ledger:
            physical += row["quantity_delta"]
            reserved += row["reserved_delta"]
            self.assertEqual((row["on_hand_after"], row["reserved_after"]), (physical, reserved))
            self.assertGreaterEqual(reserved, 0)
            self.assertGreaterEqual(physical, reserved)
        self.assertEqual(self.amounts(product), (physical, reserved, physical - reserved))
        return ledger

    @staticmethod
    def parallel(*requests):
        barrier = Barrier(len(requests), timeout=15)

        def run(client, path, payload):
            barrier.wait()
            return client.call(path, payload)

        with ThreadPoolExecutor(max_workers=len(requests)) as pool:
            jobs = [pool.submit(run, *request) for request in requests]
            return [job.result() for job in jobs]

    def test_concurrent_orders_cannot_oversell_ten_units(self):
        [product] = self.stocks(10)
        salesperson = self.staff("sales")
        orders = [self.new_order((product, 8), client=salesperson), self.new_order((product, 6))]
        requests = [
            (client, self.path(order) + "/confirm", self.operation(revision=order["revision"]))
            for client, order in zip((salesperson, self.admin), orders, strict=True)
        ]
        results = self.parallel(*requests)
        self.assertEqual(sorted(status for status, _, _ in results), [200, 409])
        winner = next(index for index, (status, _, _) in enumerate(results) if status == 200)
        loser = 1 - winner
        failed = self.call(self.path(orders[loser]))
        self.assertEqual((failed["status"], failed["items"][0]["reserved_quantity"]), ("draft", 0))
        self.assertEqual(results[loser][1]["error"]["code"], "INSUFFICIENT_STOCK")
        reserved = orders[winner]["items"][0]["ordered_quantity"]
        self.assertEqual(self.amounts(product), (10, reserved, 10 - reserved))
        ledger = self.assert_reconciled(product)
        self.assertEqual([row["kind"] for row in ledger], ["opening", "sales_reserve"])
        self.assertEqual(ledger[-1]["sales_order_id"], orders[winner]["id"])

    def test_multi_product_shortage_rolls_back_and_same_request_can_retry(self):
        first, second = self.stocks(10, 1)
        draft = self.new_order((first, 4), (second, 2))
        original_request = self.operation(revision=draft["revision"])
        error = self.confirm(draft, expected=409, body=original_request)
        self.assertEqual(error["details"][0]["product_id"], second["id"])
        current = self.call(self.path(draft))
        self.assertEqual((current["status"], current["revision"]), ("draft", draft["revision"]))
        self.assertEqual(self.amounts(first), (10, 0, 10))
        self.assertEqual(len(self.history(first)), 1)
        self.call("/inventory/adjustments", 201, self.operation(
            business_date=self.date, note="补足数量", items=[{"product_id": second["id"], "quantity_delta": 1}],
        ))
        confirmed = self.confirm(draft, body=original_request)
        self.assertEqual(confirmed["status"], "confirmed")
        self.assertEqual(self.confirm(draft, body=original_request)["id"], confirmed["id"])
        self.assertEqual(self.amounts(first), (10, 4, 6))
        self.assertEqual(self.amounts(second), (2, 2, 0))
        self.assert_reconciled(first)
        self.assert_reconciled(second)

    def test_split_shipment_duplicate_posts_close_returns_and_correction(self):
        [product] = self.stocks(10)
        draft = self.new_order((product, 7))
        draft = self.call(self.path(draft), body=self.order_body(
            (product, 8), revision=draft["revision"],
        ), method="PUT")
        order = self.confirm(draft)
        path = self.path(order)
        self.assertEqual(self.amounts(product), (10, 8, 2))
        token = self.ship_body(order, 3)
        second_session = self.login(self.username, self.password)
        results = self.parallel(
            (self.admin, path + "/shipments", token), (second_session, path + "/shipments", token),
        )
        self.assertEqual(sorted(status for status, _, _ in results), [200, 201])
        shipment = results[0][1]["data"]
        self.assertEqual(shipment["id"], results[1][1]["data"]["id"])
        changed_token = {**self.ship_body(order, 1), "idempotency_key": token["idempotency_key"]}
        self.assertEqual(self.call(path + "/shipments", 409, changed_token)["code"], "REPEATED_KEY")
        self.assertEqual(self.amounts(product), (7, 5, 2))
        second = self.call(path + "/shipments", 201, self.ship_body(order, 2))
        self.assertEqual(self.amounts(product), (5, 3, 2))
        live = self.call(path)
        close = self.operation(revision=live["revision"], note="客户取消余量")
        self.assertEqual(self.call(path + "/close-remaining", body=close)["items"][0]["closed_quantity"], 3)
        self.assertEqual(self.call(path + "/close-remaining", body=close)["status"], "closed")
        self.assertEqual(self.call(path + "/close-remaining", 409, {**close, "note": "改动原因"})["code"], "REPEATED_KEY")
        self.assertEqual(self.amounts(product), (5, 0, 5))

        returned = self.return_body(shipment, 2, 1)
        first_return = self.call("/sales/returns", 201, returned)
        self.assertEqual(self.call("/sales/returns", body=returned)["id"], first_return["id"])
        self.assertEqual(first_return["items"][0]["damaged_quantity"], 1)
        self.assertEqual(first_return["items"][0]["amount"], "9.00")
        self.call("/sales/returns", 201, self.return_body(shipment, 1, 0))
        self.assertEqual(self.call("/sales/returns", 409, self.return_body(shipment, 1, 1))["code"], "OVER_RETURN")
        self.assertEqual(self.correction(shipment, -1, 409)["code"], "CORRECTION_BELOW_RETURN")
        correction = self.correction(second, -1)
        self.assertEqual(correction["items"][0]["amount_delta"], "-4.50")
        self.assertEqual(correction["business_date"], second["business_date"])
        snapshot = self.call(path)
        self.assertEqual(snapshot["status"], "closed")
        line = snapshot["items"][0]
        self.assertEqual((line["shipped_quantity"], line["returned_quantity"], line["closed_quantity"]), (4, 3, 4))
        self.assertEqual((snapshot["shipments"][1]["items"][0]["quantity"],
                          snapshot["shipments"][1]["items"][0]["effective_quantity"]), (2, 1))
        self.assertEqual(self.amounts(product), (7, 0, 7))
        ledger = self.assert_reconciled(product)
        self.assertEqual([(row["kind"], row["quantity_delta"], row["reserved_delta"]) for row in ledger], [
            ("opening", 10, 0), ("sales_reserve", 0, 8), ("sales_shipment", -3, -3),
            ("sales_shipment", -2, -2), ("sales_release", 0, -3), ("sales_return", 1, 0),
            ("shipment_correction", 1, 0),
        ])

    def test_correction_of_completed_order_restores_original_reservation(self):
        [product] = self.stocks(6)
        order = self.confirm(self.new_order((product, 4)))
        path = self.path(order)
        shipment = self.call(path + "/shipments", 201, self.ship_body(order, 4))
        self.assertEqual(self.call(path)["status"], "completed")
        self.correction(shipment, -1)
        changed = self.call(path)
        self.assertEqual((changed["status"], changed["items"][0]["reserved_quantity"]), ("partial", 1))
        self.assertEqual(self.amounts(product), (3, 1, 2))
        self.correction(shipment, 1)
        self.assertEqual(self.call(path)["status"], "completed")
        self.assertEqual(self.amounts(product), (2, 0, 2))
        self.assert_reconciled(product)

    def test_close_and_shipment_serialize_and_returns_cannot_exceed_source(self):
        [product] = self.stocks(10)
        order = self.confirm(self.new_order((product, 8)))
        path = self.path(order)
        same_operator = self.login(self.username, self.password)
        ship_token = self.ship_body(order, 5)
        close_token = self.operation(revision=order["revision"], note="并发关闭")
        closed, shipped = self.parallel(
            (self.admin, path + "/close-remaining", close_token),
            (same_operator, path + "/shipments", ship_token),
        )
        self.assertIn((closed[0], shipped[0]), {(200, 409), (409, 201)})
        if shipped[0] == 201:
            shipment = shipped[1]["data"]
            active = self.call(path)
            self.call(path + "/close-remaining", body=self.operation(revision=active["revision"], note="关闭剩余"))
        else:
            self.assertEqual(self.amounts(product), (10, 0, 10))
            follow_up = self.confirm(self.new_order((product, 5)))
            shipment = self.call(self.path(follow_up) + "/shipments", 201, self.ship_body(follow_up, 5))
        results = self.parallel(
            (self.admin, "/sales/returns", self.return_body(shipment, 3, 3)),
            (same_operator, "/sales/returns", self.return_body(shipment, 3, 2)),
        )
        self.assertEqual(sorted(status for status, _, _ in results), [201, 409])
        self.assertEqual(self.amounts(product)[1], 0)
        self.assert_reconciled(product)

    def test_pending_stocktake_blocks_new_reservations_and_resolves_after_release(self):
        [product] = self.stocks(10)
        sales = self.staff("sales")
        warehouse = self.staff("warehouse")
        order = self.confirm(self.new_order((product, 8), client=sales), client=sales)
        preview_path = self.path(order) + "/shipment-preview"
        self.call(self.path(order) + "/shipments", 403, self.ship_body(order, 1), sales)
        self.call(preview_path, 403, client=sales)
        self.call("/sales/orders", 403, self.order_body((product, 1)), warehouse)
        self.call(self.path(order), client=warehouse)
        [line] = self.call(preview_path, client=warehouse)
        self.assertEqual(line, {
            "order_item_id": order["items"][0]["id"], "sku": product["sku"],
            "product_name": product["name"], "base_unit": "瓶", "remaining_quantity": 8,
            "on_hand": 10, "shippable_quantity": 8, "pack_size": 20, "stock_note": None,
        })
        doc = self.call("/inventory/adjustments", 201, self.operation(
            business_date=self.date, note="实盘 7 瓶，尚有预留 8 瓶",
            items=[{"product_id": product["id"], "quantity_delta": -3}],
        ), warehouse)
        self.assertEqual(doc["status"], "pending")
        [line] = self.call(preview_path, client=warehouse)
        self.assertEqual((line["remaining_quantity"], line["on_hand"], line["shippable_quantity"]), (8, 10, 7))
        self.assertIn("盘点差异", line["stock_note"])
        other = self.new_order((product, 2), client=sales)
        self.assertEqual(self.confirm(other, client=sales, expected=409)["details"][0]["pending_adjustment_id"], doc["id"])
        self.assertEqual(
            self.call(self.path(order) + "/shipments", 409, self.ship_body(order, 8), warehouse)["code"],
            "ADJUSTMENT_PENDING",
        )
        self.call(self.path(order) + "/close-remaining", body=self.operation(
            revision=order["revision"], note="与客户确认关闭",
        ), client=sales)
        self.assertEqual(self.call(preview_path, client=warehouse), [])
        posted = self.call(f"/inventory/adjustments/{doc['id']}/post", method="POST", client=warehouse)
        self.assertEqual(posted["status"], "posted")
        self.confirm(other, client=sales)
        self.assertEqual(self.amounts(product), (7, 2, 5))
        self.assert_reconciled(product)


if __name__ == "__main__":
    unittest.main(verbosity=2)
