"""Exercise workspace permissions and reporting against a disposable MySQL database."""

import os
import unittest
from datetime import datetime, timedelta, timezone
from decimal import Decimal
from secrets import token_hex, token_urlsafe
from urllib.parse import urlencode
from uuid import uuid4

from stage1_acceptance import Client


class StageFourAcceptance(unittest.TestCase):
    def setUp(self):
        self.admin = self.login(os.environ["STOCKFLOW_TEST_USERNAME"], os.environ["STOCKFLOW_TEST_PASSWORD"])
        self.key = token_hex(4)
        self.today = datetime.now(timezone(timedelta(hours=8))).date()

    def login(self, username, password):
        client = Client()
        status, response, _ = client.login(username, password)
        self.assertEqual(status, 200, response)
        return client

    def response(self, path, expected=200, body=None, client=None):
        status, response, _ = (client or self.admin).call(path, body)
        self.assertEqual(status, expected, f"{path}: {response}")
        return response

    def call(self, path, expected=200, body=None, client=None):
        response = self.response(path, expected, body, client)
        return response.get("data", response.get("error"))

    def request(self, **fields):
        return {"idempotency_key": str(uuid4()), **fields}

    def staff(self, role):
        username = f"{self.key}-{role}"
        password = token_urlsafe(20)
        self.call("/users", 201, {
            "username": username, "display_name": role, "password": password,
            "role_codes": [role], "primary_role_code": role,
        })
        return self.login(username, password)

    def category(self):
        return self.call("/categories", 201, {"name": "阶段四分类-" + self.key})

    def product(self, category, *, suffix="", threshold=None, active=True):
        return self.call("/products", 201, {
            "sku": self.key + suffix, "name": "阶段四商品-" + self.key + suffix, "category_id": category["id"],
            "base_unit": "瓶", "purchase_unit": "箱", "pack_size": 20,
            "low_stock_threshold": threshold, "active": active,
        })

    def purchase(self, product, day):
        supplier = self.call("/suppliers", 201, {"code": self.key, "name": "供应商-" + self.key})
        draft = self.call("/purchase/orders", 201, self.request(
            supplier_id=supplier["id"], business_date=day,
            items=[{"product_id": product["id"], "packages": 5, "unit_price": "80.00"}],
        ))
        return self.call(f"/purchase/orders/{draft['id']}/confirm", body=self.request(revision=draft["revision"]))

    def sale(self, product, day, units, *, confirm=True):
        order = self.call("/sales/orders", 201, self.request(
            customer_name="客户-" + self.key, business_date=day,
            items=[{"product_id": product["id"], "quantity": units, "unit_price": "10.00"}],
        ))
        if not confirm:
            return order
        return self.call(f"/sales/orders/{order['id']}/confirm", body=self.request(revision=order["revision"]))

    def open_inventory(self, product, date, quantity):
        return self.call("/inventory/adjustments/opening", 201, self.request(
            business_date=date, note="验收期初", items=[{"product_id": product["id"], "quantity": quantity}],
        ))

    def receipt(self, order, day, cartons):
        return self.call(f"/purchase/orders/{order['id']}/receipts", 201, self.request(
            business_date=day, items=[
                {"order_item_id": order["items"][0]["id"], "quantity": cartons, "unit": "purchase"},
            ],
        ))

    def shipment(self, order, day, quantity):
        return self.call(f"/sales/orders/{order['id']}/shipments", 201, self.request(
            business_date=day, items=[{"order_item_id": order["items"][0]["id"], "quantity": quantity}],
        ))

    def free_period(self):
        for offset in range(20, 200, 4):
            days = [(self.today - timedelta(days=offset + 3 - step)).isoformat() for step in range(4)]
            query = urlencode({"date_from": days[0], "date_to": days[-1], "page_size": 1})
            if not self.response("/reports/transactions?" + query)["pagination"]["total"]:
                return days
        self.fail("Use a disposable test database with an empty historical reporting period")

    def test_cross_day_chart_totals_detail_returns_and_original_date_corrections(self):
        first, second, returns_day, empty_day = self.free_period()
        category = self.category()
        product = self.product(category)
        purchase = self.purchase(product, first)
        receipt1 = self.receipt(purchase, first, 2)
        self.receipt(purchase, second, 1)
        sales = self.sale(product, first, 12)
        shipment1 = self.shipment(sales, first, 6)
        shipment2 = self.shipment(sales, second, 4)
        self.call("/purchase/returns", 201, self.request(
            receipt_id=receipt1["id"], business_date=returns_day, note="供应商退回四件",
            items=[{"receipt_item_id": receipt1["items"][0]["id"], "quantity": 4}],
        ))
        self.call("/sales/returns", 201, self.request(
            shipment_id=shipment1["id"], business_date=returns_day, note="客户退款单据",
            items=[{"shipment_item_id": shipment1["items"][0]["id"], "quantity": 2,
                    "restocked_quantity": 1, "damage_reason": "包装破损"}],
        ))
        self.call(f"/purchase/receipts/{receipt1['id']}/corrections", 201, self.request(
            note="实际少收两件", items=[{"receipt_item_id": receipt1["items"][0]["id"], "quantity_delta": -2}],
        ))
        self.call(f"/sales/shipments/{shipment2['id']}/corrections", 201, self.request(
            note="实际少发一件", items=[{"shipment_item_id": shipment2["items"][0]["id"], "quantity_delta": -1}],
        ))

        query = urlencode({"date_from": first, "date_to": empty_day})
        report = self.call("/reports/overview?" + query)
        daily = {row["business_date"]: row for row in report["daily"]}
        expected = {
            first: (6, "60.00", "152.00"), second: (3, "30.00", "80.00"),
            returns_day: (-2, "-20.00", "-16.00"), empty_day: (0, "0.00", "0.00"),
        }
        for date, amounts in expected.items():
            row = daily[date]
            self.assertEqual((row["net_sales_quantity"], row["net_sales_amount"], row["net_purchase_amount"]), amounts)
        total = report["totals"]
        self.assertEqual(total["transaction_count"], 8)
        self.assertEqual(report["transactions"]["pagination"]["total"], 8)
        self.assertEqual((total["shipped_quantity"], total["sales_return_quantity"], total["net_sales_quantity"]), (9, 2, 7))
        self.assertEqual((total["net_sales_amount"], total["net_purchase_amount"]), ("70.00", "216.00"))
        self.assertEqual(report["products"][0]["product_id"], product["id"])
        self.assertEqual(report["products"][0]["net_sales_quantity"], 7)
        self.assertEqual(report["categories"], [{"category_id": category["id"], "name": category["name"], "quantity": 9}])

        details = self.response("/reports/transactions?" + query + "&page_size=100")
        self.assertEqual(details["pagination"]["total"], 8)
        rows = details["data"]
        self.assertTrue(all(row["product_id"] == product["id"] for row in rows))
        for date, amounts in expected.items():
            postings = [row for row in rows if row["business_date"] == date]
            self.assertEqual(sum(row["net_sales_quantity"] for row in postings), amounts[0])
            for field, amount in zip(("net_sales_amount", "net_purchase_amount"), amounts[1:], strict=True):
                self.assertEqual(sum(Decimal(row[field]) for row in postings), Decimal(amount))
        correction_rows = {row["kind"]: row for row in rows if row["kind"].endswith("correction")}
        self.assertEqual(correction_rows["receipt_correction"]["original_document_id"], receipt1["id"])
        self.assertEqual(correction_rows["shipment_correction"]["original_document_id"], shipment2["id"])
        self.assertGreater(correction_rows["shipment_correction"]["posted_at"][:10], second)
        filtered = self.response("/reports/transactions?" + query + "&" + urlencode({
            "business_date": second, "kind": "shipment_correction", "q": product["sku"], "page_size": 1,
        }))
        self.assertEqual(filtered["pagination"]["total"], 1)
        self.assertEqual(filtered["data"][0]["net_sales_amount"], "-10.00")
        combined = self.call("/reports/overview?" + query + "&" + urlencode({"business_date": second, "kind": "shipment_correction"}))
        self.assertEqual(combined["totals"], total)
        self.assertEqual(combined["transactions"]["data"], filtered["data"])
        self.assertEqual(self.call(f"/sales/orders/{sales['id']}")["items"][0]["shipped_quantity"], 9)
        self.assertEqual(self.call(f"/purchase/orders/{purchase['id']}")["items"][0]["received_quantity"], 58)

    def test_role_home_pending_and_order_search_permissions(self):
        before = self.call("/workspace")
        product = self.product(self.category(), threshold=4)
        earliest = min(
            [(self.today - timedelta(days=90)).isoformat()]
            + [item["business_date"] for queue in before["queues"] for item in queue["items"] if "business_date" in item]
        )
        date = (datetime.fromisoformat(earliest) - timedelta(days=1)).date().isoformat()
        self.open_inventory(product, date, 10)
        purchase = self.purchase(product, date)
        sale = self.sale(product, date, 8)
        draft = self.sale(product, date, 1, confirm=False)
        stocktake = self.call("/inventory/adjustments", 201, self.request(
            business_date=date, note="实盘七件，预留八件", items=[{"product_id": product["id"], "quantity_delta": -3}],
        ))
        self.assertEqual(stocktake["status"], "pending")

        buyer, seller, warehouse = (self.staff(role) for role in ("purchasing", "sales", "warehouse"))
        expected = [
            (self.admin, "admin", {"pending_receipts", "pending_shipments", "pending_adjustments", "pending_product_requests"}),
            (buyer, "purchasing", {"pending_receipts"}),
            (seller, "sales", {"draft_sales", "pending_shipments"}),
            (warehouse, "warehouse", {"pending_receipts", "pending_shipments", "pending_adjustments"}),
        ]
        targets = {"pending_receipts": purchase, "pending_shipments": sale,
                   "pending_adjustments": stocktake, "draft_sales": draft}
        for operator, role, keys in expected:
            workspace = self.call("/workspace", client=operator)
            self.assertEqual(workspace["role"], role)
            self.assertEqual(workspace["stock_alert_count"], before["stock_alert_count"] + 1)
            self.assertEqual({queue["key"] for queue in workspace["queues"]}, keys)
            for queue in workspace["queues"]:
                self.assertGreaterEqual(queue["count"], len(queue["items"]))
                if queue["key"] == "pending_product_requests":
                    continue
                target = targets[queue["key"]]
                entry = next(item for item in queue["items"] if item["id"] == target["id"])
                self.assertEqual(entry["business_date"], date)
                self.assertEqual(datetime.fromisoformat(entry["created_at"]), datetime.fromisoformat(target["created_at"]))
            if role != "admin":
                self.assertEqual(self.call("/reports/overview", 403, client=operator)["code"], "FORBIDDEN")
                self.call("/reports/transactions", 403, client=operator)

        terms = urlencode({"q": self.key, "date_from": date, "date_to": date})
        self.assertEqual({row["order_type"] for row in self.call("/orders?" + terms, client=warehouse)}, {"purchase", "sales"})
        self.assertEqual({row["order_type"] for row in self.call("/orders?" + terms, client=buyer)}, {"purchase"})
        self.assertEqual({row["order_type"] for row in self.call("/orders?" + terms, client=seller)}, {"sales"})
        self.call("/orders?kind=sales", 403, client=buyer)
        self.call("/orders?kind=purchase", 403, client=seller)
        self.assertEqual(self.call("/orders?q=" + sale["number"], client=buyer), [])
        self.assertEqual(self.call("/orders?q=" + purchase["number"], client=seller), [])
        [listed_sale] = self.call("/orders?q=" + sale["number"], client=warehouse)
        self.assertEqual(listed_sale["id"], sale["id"])
        self.assertEqual(listed_sale["business_date"], date)
        created_at = datetime.fromisoformat(listed_sale["created_at"])
        self.assertEqual(created_at.utcoffset(), timedelta(0))
        self.assertEqual(created_at, datetime.fromisoformat(sale["created_at"]))

    def test_stock_alerts_use_available_and_include_zero_threshold(self):
        category = self.category()
        reserved = self.product(category, suffix="-held", threshold=3)
        zero = self.product(category, suffix="-zero", threshold=0)
        inactive = self.product(category, suffix="-off", threshold=5, active=False)
        unconfigured = self.product(category, suffix="-skip")
        plenty = self.product(category, suffix="-ok", threshold=3)
        today = self.today.isoformat()
        self.open_inventory(reserved, today, 10)
        self.open_inventory(plenty, today, 4)
        self.sale(reserved, today, 7)
        query = urlencode({"q": self.key, "page_size": 1})
        first = self.response("/inventory/alerts?" + query)
        second = self.response("/inventory/alerts?" + query + "&page=2")
        self.assertEqual(first["pagination"]["total"], 2)
        self.assertEqual(first["data"][0]["product_id"], zero["id"])
        row = second["data"][0]
        self.assertEqual((row["product_id"], row["on_hand"], row["reserved"], row["available"]), (reserved["id"], 10, 7, 3))
        self.assertNotIn(row["product_id"], {inactive["id"], unconfigured["id"], plenty["id"]})

    def test_empty_range_and_date_validation(self):
        start, _, _, end = self.free_period()
        params = urlencode({"date_from": start, "date_to": end})
        overview = self.call("/reports/overview?" + params)
        self.assertEqual(len(overview["daily"]), 4)
        self.assertEqual(overview["totals"]["net_sales_amount"], "0.00")
        self.assertEqual(overview["products"], [])
        self.assertEqual(overview["categories"], [])
        self.call("/reports/overview?date_from=" + end + "&date_to=" + start, 422)
        self.call("/reports/overview?date_to=" + (self.today + timedelta(days=1)).isoformat(), 422)
        self.call("/reports/transactions?business_date=" + self.today.isoformat() + "&" + params, 422)


if __name__ == "__main__":
    unittest.main(verbosity=2)
