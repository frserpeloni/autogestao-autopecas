import os
from decimal import Decimal
from datetime import datetime, timezone, timedelta
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient


class ProductApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        os.environ["AUTOGESTAO_DATABASE_URL"] = "sqlite:///" + str(Path(cls.temp.name) / "api_test.sqlite3").replace("\\", "/")
        os.environ["AUTOGESTAO_AUTO_CREATE_SCHEMA"] = "true"
        os.environ["AUTOGESTAO_AUTH_SECRET"] = "test-secret-for-unit-tests-only-32bytes"
        from backend.app.main import app
        from backend.app.database import SessionLocal
        from backend.app.models import User
        from backend.app.security import hash_password
        from backend.app.authorization import grant_permission
        cls.client = TestClient(app)
        cls.client.__enter__()
        with SessionLocal() as db:
            db.add_all([
                User(company_id="empresa-a", username="admin", password_hash=hash_password("senha-a"), role="admin"),
                User(company_id="empresa-a", username="owner-fixture", password_hash=hash_password("owner-fixture-pass"), role="owner"),
                User(company_id="empresa-b", username="admin", password_hash=hash_password("senha-b"), role="admin"),
                User(company_id="empresa-c", username="admin", password_hash=hash_password("senha-c"), role="admin"),
            ])
            db.flush()
            admin_a = db.query(User).filter_by(company_id="empresa-a", username="admin").one()
            owner_a = db.query(User).filter_by(company_id="empresa-a", username="owner-fixture").one()
            grant_permission(db, owner_a, admin_a, "inventory.adjust", "Permissão de ajuste concedida para testes de integração")
            grant_permission(db, owner_a, admin_a, "discount.limit.manage", "Permissão de limites concedida para testes de integração")
            grant_permission(db, owner_a, admin_a, "sale.discount.override", "Permissão de desconto concedida para testes de integração")
        cls.tokens = {}
        for company, password in [("empresa-a","senha-a"),("empresa-b","senha-b"),("empresa-c","senha-c")]:
            response = cls.client.post("/api/auth/login", json={"company_id":company,"username":"admin","password":password})
            if response.status_code != 200:
                raise AssertionError(response.text)
            cls.tokens[company] = {"Authorization":"Bearer " + response.json()["access_token"]}
        owner_login = cls.client.post("/api/auth/login", json={
            "company_id": "empresa-a", "username": "owner-fixture", "password": "owner-fixture-pass"
        })
        if owner_login.status_code != 200:
            raise AssertionError(owner_login.text)
        cls.tokens["owner"] = {"Authorization": "Bearer " + owner_login.json()["access_token"]}

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        from backend.app.database import engine
        engine.dispose()
        cls.temp.cleanup()
        for key in ("AUTOGESTAO_DATABASE_URL","AUTOGESTAO_AUTO_CREATE_SCHEMA","AUTOGESTAO_AUTH_SECRET"):
            os.environ.pop(key, None)

    def test_web_interface_is_served(self):
        page = self.client.get("/")
        script = self.client.get("/app.js")
        styles = self.client.get("/style.css")
        self.assertEqual(page.status_code, 200)
        self.assertIn("SERMAX AUTOGESTÃO", page.text)
        self.assertEqual(script.status_code, 200)
        self.assertEqual(styles.status_code, 200)

    def test_products_require_authentication(self):
        response = self.client.get("/api/products")
        self.assertEqual(response.status_code, 401)

    def test_discount_limit_management_is_admin_only_and_company_scoped(self):
        from backend.app.database import SessionLocal
        from backend.app.models import User
        from backend.app.security import hash_password
        with SessionLocal() as db:
            operator = User(company_id="empresa-a", username="operador-limite",
                            password_hash=hash_password("senha-operador"), role="operator")
            foreign = User(company_id="empresa-b", username="funcionario-b",
                           password_hash=hash_password("senha-b2"), role="operator")
            db.add_all([operator, foreign])
            db.commit()
            db.refresh(operator)
            db.refresh(foreign)
            operator_id = operator.id
            foreign_id = foreign.id
        operator_login = self.client.post("/api/auth/login", json={
            "company_id":"empresa-a","username":"operador-limite","password":"senha-operador"
        })
        operator_headers = {"Authorization":"Bearer "+operator_login.json()["access_token"]}
        denied_list = self.client.get("/api/users/discount-limits", headers=operator_headers)
        self.assertEqual(denied_list.status_code, 403)
        denied_update = self.client.patch(f"/api/users/{operator_id}/discount-limit",
            headers=operator_headers, json={"discount_limit_pct":"5.00"})
        self.assertEqual(denied_update.status_code, 403)
        admin_headers = self.tokens["empresa-a"]
        updated = self.client.patch(f"/api/users/{operator_id}/discount-limit",
            headers=admin_headers, json={"discount_limit_pct":"7.50"})
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(Decimal(updated.json()["discount_limit_pct"]), Decimal("7.50"))
        listing = self.client.get("/api/users/discount-limits", headers=admin_headers)
        self.assertEqual(listing.status_code, 200, listing.text)
        self.assertTrue(any(item["id"] == operator_id for item in listing.json()))
        foreign_update = self.client.patch(f"/api/users/{foreign_id}/discount-limit",
            headers=admin_headers, json={"discount_limit_pct":"10.00"})
        self.assertEqual(foreign_update.status_code, 404)

    def test_create_and_list_product_is_company_scoped(self):
        payload = {"sku":"FREIO-001","description":"Pastilha de freio"}
        created = self.client.post("/api/products", headers=self.tokens["empresa-a"], json=payload)
        self.assertEqual(created.status_code, 201, created.text)
        product_id = created.json()["id"]
        same = self.client.get("/api/products", headers=self.tokens["empresa-a"])
        other = self.client.get("/api/products", headers=self.tokens["empresa-b"])
        self.assertIn(product_id, [item["id"] for item in same.json()])
        self.assertNotIn(product_id, [item["id"] for item in other.json()])
        hidden = self.client.get("/api/products/" + str(product_id), headers=self.tokens["empresa-b"])
        self.assertEqual(hidden.status_code, 404)

    def test_duplicate_sku_is_rejected_per_company(self):
        payload = {"sku":"OLEO-001","description":"Óleo motor"}
        first = self.client.post("/api/products", headers=self.tokens["empresa-c"], json=payload)
        second = self.client.post("/api/products", headers=self.tokens["empresa-c"], json=payload)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)

    def test_vehicle_application_is_scoped_and_validated(self):
        created = self.client.post("/api/products", headers=self.tokens["empresa-a"],
                                   json={"sku":"PAST-01","description":"Pastilha"})
        product_id = created.json()["id"]
        application = self.client.post(
            f"/api/products/{product_id}/applications",
            headers=self.tokens["empresa-a"],
            json={"vehicle_make":"Fiat","vehicle_model":"Siena","year_start":2008,"year_end":2012,"engine":"1.0"}
        )
        self.assertEqual(application.status_code, 201, application.text)
        hidden = self.client.get(f"/api/products/{product_id}/applications", headers=self.tokens["empresa-b"])
        self.assertEqual(hidden.status_code, 404)

    def test_invalid_year_range_is_rejected(self):
        created = self.client.post("/api/products", headers=self.tokens["empresa-a"],
                                   json={"sku":"FILT-01","description":"Filtro"})
        response = self.client.post(
            f"/api/products/{created.json()['id']}/applications",
            headers=self.tokens["empresa-a"],
            json={"vehicle_make":"Fiat","vehicle_model":"Uno","year_start":2015,"year_end":2010}
        )
        self.assertEqual(response.status_code, 422)


    def test_inventory_movements_and_prevent_negative_stock(self):
        headers = self.tokens["empresa-a"]
        product = self.client.post("/api/products", headers=headers, json={
            "sku":"ESTOQUE-BASE-01","description":"Filtro de óleo"
        })
        product_id = product.json()["id"]
        incoming = self.client.post(f"/api/products/{product_id}/inventory/movements", headers=headers, json={
            "direction":"IN","quantity":"10.000","unit_cost":"12.5000"
        })
        self.assertEqual(incoming.status_code, 201, incoming.text)
        outgoing = self.client.post(f"/api/products/{product_id}/inventory/movements", headers=headers, json={
            "direction":"OUT","quantity":"3.000"
        })
        self.assertEqual(outgoing.status_code, 201, outgoing.text)
        stock = self.client.get(f"/api/products/{product_id}/stock", headers=headers)
        self.assertEqual(stock.json()["quantity"], "7.000")
        denied = self.client.post(f"/api/products/{product_id}/inventory/movements", headers=headers, json={
            "direction":"OUT","quantity":"8.000"
        })
        self.assertEqual(denied.status_code, 409)

    def test_purchase_receipt_updates_stock_once(self):
        headers = self.tokens["empresa-a"]
        supplier = self.client.post("/api/suppliers", headers=headers, json={
            "name":"Distribuidora Teste","document":"123"
        })
        self.assertEqual(supplier.status_code, 201, supplier.text)
        product = self.client.post("/api/products", headers=headers, json={
            "sku":"COMPRA-001","description":"Filtro de ar"
        })
        self.assertEqual(product.status_code, 201, product.text)
        purchase = self.client.post("/api/purchases", headers=headers, json={
            "supplier_id":supplier.json()["id"],
            "number":"PED-TESTE-001",
            "items":[{"product_id":product.json()["id"],"quantity":"5.000","unit_cost":"8.2500"}]
        })
        self.assertEqual(purchase.status_code, 201, purchase.text)
        purchase_id = purchase.json()["id"]
        pending = self.client.get("/api/purchases", headers=headers)
        self.assertEqual(pending.status_code, 200, pending.text)
        pending_item = next(item for item in pending.json() if item["id"] == purchase_id)
        self.assertEqual(pending_item["status"], "OPEN")
        received = self.client.post(f"/api/purchases/{purchase_id}/receive", headers=headers)
        self.assertEqual(received.status_code, 200, received.text)
        self.assertEqual(received.json()["status"], "RECEIVED")
        stock = self.client.get(f"/api/products/{product.json()['id']}/stock", headers=headers)
        self.assertEqual(stock.json()["quantity"], "5.000")
        duplicate = self.client.post(f"/api/purchases/{purchase_id}/receive", headers=headers)
        self.assertEqual(duplicate.status_code, 409)
        stock_after = self.client.get(f"/api/products/{product.json()['id']}/stock", headers=headers)
        self.assertEqual(stock_after.json()["quantity"], "5.000")

    def test_purchase_with_multiple_items_receives_all_products(self):
        headers = self.tokens["empresa-a"]
        supplier = self.client.post("/api/suppliers", headers=headers, json={
            "name":"Fornecedor Compra Multipla"
        })
        self.assertEqual(supplier.status_code, 201, supplier.text)
        products = []
        for sku in ("COMPRA-MULTI-01", "COMPRA-MULTI-02"):
            response = self.client.post("/api/products", headers=headers, json={
                "sku":sku,"description":"Produto " + sku
            })
            self.assertEqual(response.status_code, 201, response.text)
            products.append(response.json())
        purchase = self.client.post("/api/purchases", headers=headers, json={
            "supplier_id":supplier.json()["id"],
            "number":"PED-MULTI-001",
            "items":[
                {"product_id":products[0]["id"],"quantity":"2.000","unit_cost":"5.0000"},
                {"product_id":products[1]["id"],"quantity":"3.000","unit_cost":"7.0000"}
            ]
        })
        self.assertEqual(purchase.status_code, 201, purchase.text)
        self.assertEqual(len(purchase.json()["items"]), 2)
        received = self.client.post(
            f"/api/purchases/{purchase.json()['id']}/receive", headers=headers
        )
        self.assertEqual(received.status_code, 200, received.text)
        for product, expected in zip(products, ("2.000", "3.000")):
            stock = self.client.get(
                f"/api/products/{product['id']}/stock", headers=headers
            )
            self.assertEqual(stock.json()["quantity"], expected)

    def test_purchase_requires_at_least_one_item(self):
        headers = self.tokens["empresa-a"]
        supplier = self.client.post("/api/suppliers", headers=headers, json={
            "name":"Fornecedor Sem Itens"
        })
        self.assertEqual(supplier.status_code, 201, supplier.text)
        rejected = self.client.post("/api/purchases", headers=headers, json={
            "supplier_id":supplier.json()["id"],
            "number":"PED-VAZIO-001",
            "items":[]
        })
        self.assertEqual(rejected.status_code, 422, rejected.text)

    def test_purchase_cannot_use_other_company_supplier_or_product(self):
        headers_a = self.tokens["empresa-a"]
        headers_b = self.tokens["empresa-b"]
        supplier = self.client.post("/api/suppliers", headers=headers_b, json={"name":"Fornecedor B"})
        product = self.client.post("/api/products", headers=headers_b, json={
            "sku":"PROD-B-01","description":"Produto B"
        })
        response = self.client.post("/api/purchases", headers=headers_a, json={
            "supplier_id":supplier.json()["id"],
            "number":"PED-ISOLAMENTO-01",
            "items":[{"product_id":product.json()["id"],"quantity":"1.000","unit_cost":"1.0000"}]
        })
        self.assertEqual(response.status_code, 404)


    def test_concurrent_stock_out_cannot_make_stock_negative(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        headers = self.tokens["empresa-a"]
        product = self.client.post("/api/products", headers=headers, json={
            "sku":"ESTOQUE-CONCORRENTE-01","description":"Produto para teste concorrente"
        })
        self.assertEqual(product.status_code, 201, product.text)
        product_id = product.json()["id"]
        incoming = self.client.post(
            f"/api/products/{product_id}/inventory/movements",
            headers=headers,
            json={"direction":"IN","quantity":"1.000","unit_cost":"2.0000"}
        )
        self.assertEqual(incoming.status_code, 201, incoming.text)

        barrier = Barrier(2)
        def attempt_out():
            barrier.wait(timeout=10)
            return self.client.post(
                f"/api/products/{product_id}/inventory/movements",
                headers=headers,
                json={"direction":"OUT","quantity":"1.000"}
            )

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: attempt_out(), range(2)))

        self.assertEqual(sorted(response.status_code for response in responses), [201, 409])
        stock = self.client.get(f"/api/products/{product_id}/stock", headers=headers)
        self.assertEqual(Decimal(stock.json()["quantity"]), Decimal("0"))
        movements = self.client.get(
            f"/api/products/{product_id}/inventory/movements", headers=headers
        )
        outgoing = [item for item in movements.json() if item["direction"] == "OUT"]
        self.assertEqual(len(outgoing), 1)

    def test_concurrent_purchase_receipt_creates_stock_once(self):
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier

        headers = self.tokens["empresa-a"]
        supplier = self.client.post("/api/suppliers", headers=headers, json={
            "name":"Fornecedor Concorrência"
        })
        self.assertEqual(supplier.status_code, 201, supplier.text)
        product = self.client.post("/api/products", headers=headers, json={
            "sku":"COMPRA-CONCORRENTE-01","description":"Produto compra concorrente"
        })
        self.assertEqual(product.status_code, 201, product.text)
        purchase = self.client.post("/api/purchases", headers=headers, json={
            "supplier_id":supplier.json()["id"],
            "number":"PED-CONCORRENTE-001",
            "items":[{"product_id":product.json()["id"],"quantity":"4.000","unit_cost":"3.0000"}]
        })
        self.assertEqual(purchase.status_code, 201, purchase.text)
        purchase_id = purchase.json()["id"]
        barrier = Barrier(2)

        def attempt_receive():
            barrier.wait(timeout=10)
            return self.client.post(f"/api/purchases/{purchase_id}/receive", headers=headers)

        with ThreadPoolExecutor(max_workers=2) as pool:
            responses = list(pool.map(lambda _: attempt_receive(), range(2)))

        self.assertEqual(sorted(response.status_code for response in responses), [200, 409])
        stock = self.client.get(f"/api/products/{product.json()['id']}/stock", headers=headers)
        self.assertEqual(stock.json()["quantity"], "4.000")
        movements = self.client.get(
            f"/api/products/{product.json()['id']}/inventory/movements", headers=headers
        )
        self.assertEqual(len(movements.json()), 1)


    def test_open_purchase_can_be_edited_and_audit_is_recorded(self):
        headers = self.tokens["empresa-a"]
        supplier = self.client.post("/api/suppliers", headers=headers, json={"name":"Fornecedor Editável"})
        p1 = self.client.post("/api/products", headers=headers, json={"sku":"EDIT-01","description":"Produto antigo"})
        p2 = self.client.post("/api/products", headers=headers, json={"sku":"EDIT-02","description":"Produto novo"})
        purchase = self.client.post("/api/purchases", headers=headers, json={
            "supplier_id": supplier.json()["id"], "number":"PED-EDIT-01",
            "items":[{"product_id":p1.json()["id"],"quantity":"2.000","unit_cost":"4.0000"}]
        })
        purchase_id = purchase.json()["id"]
        updated = self.client.put(f"/api/purchases/{purchase_id}", headers=headers, json={
            "supplier_id": supplier.json()["id"], "number":"PED-EDIT-01",
            "notes":"Conferido", "items":[{"product_id":p2.json()["id"],"quantity":"3.000","unit_cost":"7.0000"}]
        })
        self.assertEqual(updated.status_code, 200, updated.text)
        self.assertEqual(updated.json()["items"][0]["product_id"], p2.json()["id"])
        audit = self.client.get(f"/api/purchases/{purchase_id}/audit", headers=headers)
        self.assertEqual(audit.status_code, 200)
        self.assertEqual(audit.json()[0]["action"], "UPDATED")
        self.assertEqual(audit.json()[0]["actor"], "admin")

    def test_open_purchase_can_be_cancelled_without_stock_change(self):
        headers = self.tokens["empresa-a"]
        supplier = self.client.post("/api/suppliers", headers=headers, json={"name":"Fornecedor Cancelável"})
        product = self.client.post("/api/products", headers=headers, json={"sku":"CANCEL-01","description":"Produto cancelável"})
        purchase = self.client.post("/api/purchases", headers=headers, json={
            "supplier_id": supplier.json()["id"], "number":"PED-CANCEL-01",
            "items":[{"product_id":product.json()["id"],"quantity":"6.000","unit_cost":"2.0000"}]
        })
        purchase_id = purchase.json()["id"]
        cancelled = self.client.delete(f"/api/purchases/{purchase_id}", headers=headers)
        self.assertEqual(cancelled.status_code, 200, cancelled.text)
        self.assertEqual(cancelled.json()["status"], "CANCELLED")
        stock = self.client.get(f"/api/products/{product.json()['id']}/stock", headers=headers)
        self.assertEqual(Decimal(stock.json()["quantity"]), Decimal("0"))
        audit = self.client.get(f"/api/purchases/{purchase_id}/audit", headers=headers)
        self.assertEqual(audit.json()[0]["action"], "CANCELLED")

    def test_received_purchase_cannot_be_edited_or_cancelled(self):
        headers = self.tokens["empresa-a"]
        supplier = self.client.post("/api/suppliers", headers=headers, json={"name":"Fornecedor Recebido"})
        product = self.client.post("/api/products", headers=headers, json={"sku":"LOCK-01","description":"Produto bloqueado"})
        purchase = self.client.post("/api/purchases", headers=headers, json={
            "supplier_id": supplier.json()["id"], "number":"PED-LOCK-01",
            "items":[{"product_id":product.json()["id"],"quantity":"1.000","unit_cost":"2.0000"}]
        })
        purchase_id = purchase.json()["id"]
        self.assertEqual(self.client.post(f"/api/purchases/{purchase_id}/receive", headers=headers).status_code, 200)
        payload = {"supplier_id":supplier.json()["id"],"number":"PED-LOCK-01",
                   "items":[{"product_id":product.json()["id"],"quantity":"2.000","unit_cost":"2.0000"}]}
        self.assertEqual(self.client.put(f"/api/purchases/{purchase_id}", headers=headers, json=payload).status_code, 409)
        self.assertEqual(self.client.delete(f"/api/purchases/{purchase_id}", headers=headers).status_code, 409)


    def test_pos_sale_registers_payment_and_decrements_stock_once(self):
        headers = self.tokens["empresa-a"]
        opened = self.client.post("/api/cash-registers", headers=headers, json={"opening_float":"100.00"})
        self.assertEqual(opened.status_code, 201, opened.text)
        product = self.client.post("/api/products", headers=headers, json={
            "sku":"PDV-001","description":"Produto PDV","sale_price":"10.00"
        })
        self.assertEqual(product.status_code, 201, product.text)
        product_id = product.json()["id"]
        incoming = self.client.post(f"/api/products/{product_id}/inventory/movements", headers=headers, json={
            "direction":"IN","quantity":"5.000","unit_cost":"4.0000"
        })
        self.assertEqual(incoming.status_code, 201, incoming.text)
        payload = {
            "idempotency_key":"teste-venda-pdv-0001",
            "register_id":opened.json()["id"],
            "items":[{"product_id":product_id,"quantity":"2.000","discount":"0.00"}],
            "payments":[{"method":"DINHEIRO","amount":"20.00"}]
        }
        sale = self.client.post("/api/sales", headers=headers, json=payload)
        self.assertEqual(sale.status_code, 201, sale.text)
        self.assertEqual(sale.json()["total"], "20.00")
        self.assertEqual(len(sale.json()["items"]), 1)
        duplicate = self.client.post("/api/sales", headers=headers, json=payload)
        self.assertEqual(duplicate.status_code, 201, duplicate.text)
        self.assertEqual(duplicate.json()["id"], sale.json()["id"])
        mismatched_register_retry = self.client.post("/api/sales", headers=headers, json={
            **payload,
            "register_id": opened.json()["id"] + 999,
        })
        self.assertEqual(mismatched_register_retry.status_code, 409, mismatched_register_retry.text)
        stock = self.client.get(f"/api/products/{product_id}/stock", headers=headers)
        self.assertEqual(stock.json()["quantity"], "3.000")
        closed = self.client.post(f"/api/cash-registers/{opened.json()['id']}/close", headers=headers)
        self.assertEqual(closed.status_code, 200, closed.text)
        stale_register_sale = self.client.post("/api/sales", headers=headers, json={
            "idempotency_key":"teste-venda-caixa-fechado-001",
            "register_id":opened.json()["id"],
            "items":[{"product_id":product_id,"quantity":"1.000","discount":"0.00"}],
            "payments":[{"method":"DINHEIRO","amount":"10.00"}]
        })
        self.assertEqual(stale_register_sale.status_code, 409, stale_register_sale.text)

    def _close_open_cash_register(self, headers):
        current = self.client.get("/api/cash-registers/current", headers=headers)
        self.assertEqual(current.status_code, 200, current.text)
        if current.json().get("status") == "OPEN":
            closed = self.client.post(
                f"/api/cash-registers/{current.json()['id']}/close",
                headers=headers,
            )
            self.assertEqual(closed.status_code, 200, closed.text)

    def test_split_payment_is_reported_by_method_at_cash_close(self):
        headers = self.tokens["empresa-a"]
        self._close_open_cash_register(headers)
        opened = self.client.post("/api/cash-registers", headers=headers, json={"opening_float":"30.00"})
        self.assertEqual(opened.status_code, 201, opened.text)
        product = self.client.post("/api/products", headers=headers, json={
            "sku":"PDV-SPLIT-01","description":"Produto pagamento dividido","sale_price":"20.00"
        })
        product_id = product.json()["id"]
        incoming = self.client.post(f"/api/products/{product_id}/inventory/movements", headers=headers, json={
            "direction":"IN","quantity":"2.000","unit_cost":"8.0000"
        })
        self.assertEqual(incoming.status_code, 201, incoming.text)
        sale = self.client.post("/api/sales", headers=headers, json={
            "idempotency_key":"teste-pagamento-dividido-fechamento-01",
            "items":[{"product_id":product_id,"quantity":"1.000","discount":"0.00"}],
            "payments":[
                {"method":"DINHEIRO","amount":"10.00"},
                {"method":"CARTAO","amount":"10.00","machine":"Maquininha Teste"}
            ]
        })
        self.assertEqual(sale.status_code, 201, sale.text)
        closed = self.client.post(f"/api/cash-registers/{opened.json()['id']}/close", headers=headers)
        self.assertEqual(closed.status_code, 200, closed.text)
        report = closed.json()
        self.assertEqual(Decimal(report["cash_sales"]), Decimal("10.00"))
        self.assertEqual(Decimal(report["pix_sales"]), Decimal("0.00"))
        self.assertEqual(Decimal(report["card_sales"]), Decimal("10.00"))
        self.assertEqual(Decimal(report["expected_cash"]), Decimal("40.00"))

    def test_pos_rejects_payment_total_mismatch(self):
        headers = self.tokens["empresa-a"]
        self.client.post("/api/cash-registers", headers=headers, json={"opening_float":"0.00"})
        product = self.client.post("/api/products", headers=headers, json={
            "sku":"PDV-PAG-001","description":"Produto pagamento","sale_price":"15.00"
        })
        product_id = product.json()["id"]
        self.client.post(f"/api/products/{product_id}/inventory/movements", headers=headers, json={
            "direction":"IN","quantity":"2.000","unit_cost":"5.0000"
        })
        response = self.client.post("/api/sales", headers=headers, json={
            "idempotency_key":"teste-pagamento-invalido-01",
            "items":[{"product_id":product_id,"quantity":"1.000"}],
            "payments":[{"method":"PIX","amount":"14.00"}]
        })
        self.assertEqual(response.status_code, 422, response.text)
        stock = self.client.get(f"/api/products/{product_id}/stock", headers=headers)
        self.assertEqual(stock.json()["quantity"], "2.000")
        current = self.client.get("/api/cash-registers/current", headers=headers)
        self.assertEqual(current.status_code, 200, current.text)
        closed = self.client.post(f"/api/cash-registers/{current.json()['id']}/close", headers=headers)
        self.assertEqual(closed.status_code, 200, closed.text)

    def test_sales_history_filters_dates_and_isolates_company(self):
        headers = self.tokens["empresa-a"]
        self._close_open_cash_register(headers)
        opened = self.client.post("/api/cash-registers", headers=headers, json={"opening_float":"0.00"})
        self.assertEqual(opened.status_code, 201, opened.text)
        product = self.client.post("/api/products", headers=headers, json={
            "sku":"HIST-001","description":"Produto histórico","sale_price":"25.00"
        })
        self.assertEqual(product.status_code, 201, product.text)
        product_id = product.json()["id"]
        incoming = self.client.post(f"/api/products/{product_id}/inventory/movements", headers=headers, json={
            "direction":"IN","quantity":"3.000","unit_cost":"10.0000"
        })
        self.assertEqual(incoming.status_code, 201, incoming.text)
        sale = self.client.post("/api/sales", headers=headers, json={
            "idempotency_key":"historico-venda-teste-001",
            "items":[{"product_id":product_id,"quantity":"1.000","discount":"0.00"}],
            "payments":[{"method":"PIX","amount":"25.00"}]
        })
        self.assertEqual(sale.status_code, 201, sale.text)
        listed = self.client.get("/api/sales?limit=200", headers=headers)
        self.assertEqual(listed.status_code, 200, listed.text)
        match = next(item for item in listed.json() if item["id"] == sale.json()["id"])
        self.assertEqual(match["payments"][0]["method"], "PIX")
        self.assertEqual(match["items"][0]["sku"], "HIST-001")
        created_at = datetime.fromisoformat(match["created_at"].replace("Z", "+00:00"))
        created_day = created_at.astimezone(timezone(timedelta(hours=-3))).date().isoformat()
        filtered = self.client.get(f"/api/sales?date_from={created_day}&date_to={created_day}", headers=headers)
        self.assertEqual(filtered.status_code, 200, filtered.text)
        self.assertTrue(any(item["id"] == sale.json()["id"] for item in filtered.json()))
        foreign = self.client.get("/api/sales", headers=self.tokens["empresa-b"])
        self.assertEqual(foreign.status_code, 200, foreign.text)
        self.assertFalse(any(item["id"] == sale.json()["id"] for item in foreign.json()))
        invalid = self.client.get("/api/sales?date_from=2026-12-05&date_to=2026-12-01", headers=headers)
        self.assertEqual(invalid.status_code, 422)
        closed = self.client.post(f"/api/cash-registers/{opened.json()['id']}/close", headers=headers)
        self.assertEqual(closed.status_code, 200, closed.text)


    def test_sales_management_report_aggregates_payments_and_operator_with_company_scope(self):
        from backend.app.database import SessionLocal
        from backend.app.models import User
        from backend.app.security import hash_password
        from backend.app.authorization import grant_permission

        with SessionLocal() as db:
            admin = User(company_id="empresa-relatorio", username="admin",
                         password_hash=hash_password("senha-relatorio"), role="admin",
                         discount_limit_pct=20)
            owner = User(company_id="empresa-relatorio", username="owner-relatorio",
                         password_hash=hash_password("owner-relatorio-pass"), role="owner")
            db.add_all([admin, owner])
            db.flush()
            grant_permission(db, owner, admin, "inventory.adjust", "Ajuste autorizado para teste do relatório")
        login = self.client.post("/api/auth/login", json={
            "company_id":"empresa-relatorio","username":"admin","password":"senha-relatorio"
        })
        self.assertEqual(login.status_code, 200, login.text)
        headers = {"Authorization":"Bearer " + login.json()["access_token"]}

        opened = self.client.post("/api/cash-registers", headers=headers, json={"opening_float":"0.00"})
        self.assertEqual(opened.status_code, 201, opened.text)
        register_id = opened.json()["id"]
        try:
            product = self.client.post("/api/products", headers=headers, json={
                "sku":"RELATORIO-001","description":"Produto relatório","sale_price":"30.00"
            })
            self.assertEqual(product.status_code, 201, product.text)
            product_id = product.json()["id"]
            incoming = self.client.post(f"/api/products/{product_id}/inventory/movements", headers=headers, json={
                "direction":"IN","quantity":"2.000","unit_cost":"10.0000"
            })
            self.assertEqual(incoming.status_code, 201, incoming.text)
            sale = self.client.post("/api/sales", headers=headers, json={
                "idempotency_key":"relatorio-gerencial-teste-001",
                "items":[{"product_id":product_id,"quantity":"1.000","discount":"5.00"}],
                "payments":[
                    {"method":"DINHEIRO","amount":"10.00"},
                    {"method":"CARTAO","amount":"15.00","machine":"Maquininha A"}
                ]
            })
            self.assertEqual(sale.status_code, 201, sale.text)

            report = self.client.get("/api/reports/sales", headers=headers)
            self.assertEqual(report.status_code, 200, report.text)
            data = report.json()
            self.assertEqual(data["sales_count"], 1)
            self.assertEqual(Decimal(data["subtotal"]), Decimal("30.00"))
            self.assertEqual(Decimal(data["discount_total"]), Decimal("5.00"))
            self.assertEqual(Decimal(data["total"]), Decimal("25.00"))
            self.assertEqual(Decimal(data["average_ticket"]), Decimal("25.00"))
            self.assertEqual({(p["method"], p["machine"]): Decimal(p["total"]) for p in data["payments"]},
                             {("DINHEIRO", None): Decimal("10.00"), ("CARTAO", "Maquininha A"): Decimal("15.00")})
            self.assertEqual(data["operators"][0]["operator"], "admin")
            self.assertEqual(data["operators"][0]["sales_count"], 1)
            self.assertEqual(Decimal(data["operators"][0]["subtotal"]), Decimal("30.00"))
            self.assertEqual(Decimal(data["operators"][0]["discount_total"]), Decimal("5.00"))
            self.assertEqual(Decimal(data["operators"][0]["total"]), Decimal("25.00"))

            from datetime import datetime, timedelta, timezone
            sale_date = datetime.fromisoformat(sale.json()["created_at"].replace("Z", "+00:00"))
            local_date = sale_date.astimezone(timezone(timedelta(hours=-3))).date().isoformat()
            filtered = self.client.get(
                f"/api/reports/sales?date_from={local_date}&date_to={local_date}", headers=headers
            )
            self.assertEqual(filtered.status_code, 200, filtered.text)
            self.assertEqual(filtered.json()["sales_count"], 1)
            self.assertEqual(Decimal(filtered.json()["total"]), Decimal("25.00"))

            foreign = self.client.get("/api/reports/sales", headers=self.tokens["empresa-b"])
            self.assertEqual(foreign.status_code, 200, foreign.text)
            self.assertEqual(foreign.json()["sales_count"], 0)
            invalid = self.client.get("/api/reports/sales?date_from=2026-12-10&date_to=2026-12-01", headers=headers)
            self.assertEqual(invalid.status_code, 422)
        finally:
            closed = self.client.post(f"/api/cash-registers/{register_id}/close", headers=headers)
            self.assertEqual(closed.status_code, 200, closed.text)



    def test_manual_payable_lifecycle_and_company_isolation(self):
        from sqlalchemy import select
        from backend.app.database import SessionLocal
        from backend.app.models import User
        from backend.app.security import hash_password
        from backend.app.authorization import grant_permission

        with SessionLocal() as db:
            db.add(User(
                company_id="empresa-a", username="admin-finance",
                password_hash=hash_password("senha-finance"), role="admin",
            ))
            db.commit()
        finance_login = self.client.post("/api/auth/login", json={
            "company_id": "empresa-a", "username": "admin-finance", "password": "senha-finance"
        })
        self.assertEqual(finance_login.status_code, 200, finance_login.text)
        headers = {"Authorization": "Bearer " + finance_login.json()["access_token"]}
        supplier = self.client.post("/api/suppliers", headers=headers, json={"name": "Fornecedor Financeiro"})
        self.assertEqual(supplier.status_code, 201, supplier.text)
        created = self.client.post("/api/finance/payables", headers=headers, json={
            "supplier_id": supplier.json()["id"], "description": "Boleto de peças",
            "document_number": "BOL-001", "amount": "325.90", "due_date": "2026-12-20"
        })
        self.assertEqual(created.status_code, 201, created.text)
        item = created.json()
        self.assertEqual(item["status"], "OPEN")
        self.assertEqual(item["amount"], "325.90")
        foreign = self.client.get("/api/finance/payables", headers=self.tokens["empresa-b"])
        self.assertEqual(foreign.status_code, 200)
        self.assertFalse(any(row["id"] == item["id"] for row in foreign.json()))

        from sqlalchemy import select
        from backend.app.database import SessionLocal
        from backend.app.models import User
        from backend.app.security import hash_password
        from backend.app.authorization import grant_permission
        with SessionLocal() as db:
            db.add(User(company_id="empresa-a", username="operador-fin",
                        password_hash=hash_password("oper-pass"), role="operator"))
            db.commit()
        login = self.client.post("/api/auth/login", json={
            "company_id": "empresa-a", "username": "operador-fin", "password": "oper-pass"
        })
        operator_headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        denied_operator = self.client.post(
            f"/api/finance/payables/{item['id']}/pay",
            headers=operator_headers, json={"payment_method": "PIX"},
        )
        self.assertEqual(denied_operator.status_code, 403)

        denied_admin_pay = self.client.post(
            f"/api/finance/payables/{item['id']}/pay",
            headers=headers, json={"payment_method": "PIX"},
        )
        self.assertEqual(denied_admin_pay.status_code, 403)

        second = self.client.post("/api/finance/payables", headers=headers, json={
            "supplier_id": supplier.json()["id"], "description": "Título para cancelamento",
            "amount": "80.00", "due_date": "2026-12-22"
        })
        self.assertEqual(second.status_code, 201, second.text)
        denied_admin_cancel = self.client.post(
            f"/api/finance/payables/{second.json()['id']}/cancel", headers=headers
        )
        self.assertEqual(denied_admin_cancel.status_code, 403)

        with SessionLocal() as db:
            admin = db.scalar(select(User).where(
                User.company_id == "empresa-a", User.username == "admin-finance"
            ))
            owner = User(
                company_id="empresa-a", username="owner-finance",
                password_hash=hash_password("owner-finance-pass"), role="owner",
            )
            db.add(owner)
            db.flush()
            grant_permission(db, owner, admin, "payable.pay", "Responsável financeiro autorizado")
            grant_permission(db, owner, admin, "payable.cancel", "Responsável financeiro autorizado")

        refreshed_login = self.client.post("/api/auth/login", json={
            "company_id": "empresa-a", "username": "admin-finance", "password": "senha-finance"
        })
        self.assertEqual(refreshed_login.status_code, 200, refreshed_login.text)
        headers = {"Authorization": "Bearer " + refreshed_login.json()["access_token"]}
        finance_permissions = self.client.get("/api/auth/permissions", headers=headers)
        self.assertEqual(finance_permissions.status_code, 200, finance_permissions.text)
        self.assertIn("payable.pay", finance_permissions.json()["permissions"])
        self.assertIn("payable.cancel", finance_permissions.json()["permissions"])

        paid = self.client.post(
            f"/api/finance/payables/{item['id']}/pay",
            headers=headers, json={"payment_method": "PIX"},
        )
        self.assertEqual(paid.status_code, 200, paid.text)
        self.assertEqual(paid.json()["status"], "PAID")
        self.assertEqual(paid.json()["payment_method"], "PIX")
        duplicate = self.client.post(
            f"/api/finance/payables/{item['id']}/pay",
            headers=headers, json={"payment_method": "PIX"},
        )
        self.assertEqual(duplicate.status_code, 409)
        invalid_payment = self.client.post(
            f"/api/finance/payables/{item['id']}/pay", headers=headers, json={}
        )
        self.assertEqual(invalid_payment.status_code, 422)

        cancelled = self.client.post(
            f"/api/finance/payables/{second.json()['id']}/cancel", headers=headers
        )
        self.assertEqual(cancelled.status_code, 200, cancelled.text)
        paid_after_cancel = self.client.post(
            f"/api/finance/payables/{second.json()['id']}/pay",
            headers=headers, json={"payment_method": "PIX"}
        )
        self.assertEqual(paid_after_cancel.status_code, 409)

    def test_purchase_does_not_create_payable_automatically(self):
        headers = self.tokens["empresa-a"]
        before = self.client.get("/api/finance/payables", headers=headers)
        self.assertEqual(before.status_code, 200, before.text)
        payable_ids_before = {row["id"] for row in before.json()}
        supplier = self.client.post("/api/suppliers", headers=headers, json={"name": "Fornecedor Sem Integração"})
        product = self.client.post("/api/products", headers=headers, json={"sku": "FIN-001", "description": "Produto teste"})
        purchase = self.client.post("/api/purchases", headers=headers, json={
            "supplier_id": supplier.json()["id"], "number": "COMPRA-SEM-FIN",
            "items": [{"product_id": product.json()["id"], "quantity": "1.000", "unit_cost": "50.0000"}]
        })
        self.assertEqual(purchase.status_code, 201, purchase.text)
        payables = self.client.get("/api/finance/payables", headers=headers)
        self.assertEqual(payables.status_code, 200)
        self.assertEqual({row["id"] for row in payables.json()}, payable_ids_before)

    def test_cash_and_sales_are_isolated_by_operational_pos(self):
        from sqlalchemy import select
        from backend.app.database import SessionLocal
        from backend.app.models import Company, Branch, PointOfSale, User, UserBranchAccess
        from backend.app.security import hash_password, issue_context_token

        with SessionLocal() as db:
            company = db.get(Company, "empresa-a")
            if company is None:
                db.add(Company(id="empresa-a", display_name="Empresa A", active=True))
                db.flush()
            admin = db.scalar(select(User).where(
                User.company_id == "empresa-a", User.username == "admin"
            ))
            operator = User(
                company_id="empresa-a", username="operador-pos-scope",
                password_hash=hash_password("senha-operador-pos"), role="operator",
            )
            db.add(operator)
            db.flush()
            branch = Branch(company_id="empresa-a", code="SCOPE-01", name="Filial Escopo")
            db.add(branch)
            db.flush()
            pos1 = PointOfSale(
                company_id="empresa-a", branch_id=branch.id,
                code="SCOPE-PDV-01", name="PDV Escopo 1",
            )
            pos2 = PointOfSale(
                company_id="empresa-a", branch_id=branch.id,
                code="SCOPE-PDV-02", name="PDV Escopo 2",
            )
            db.add_all([pos1, pos2])
            db.flush()
            for target in (admin, operator):
                db.add(UserBranchAccess(
                    company_id="empresa-a", user_id=target.id, branch_id=branch.id,
                    granted_by_user_id=admin.id, reason="Teste de escopo por PDV",
                    created_at=datetime.now(timezone.utc),
                ))
            tokens = {
                "admin_pos1": issue_context_token(admin, branch, pos1, db),
                "admin_pos2": issue_context_token(admin, branch, pos2, db),
                "operator_pos1": issue_context_token(operator, branch, pos1, db),
                "operator_pos2": issue_context_token(operator, branch, pos2, db),
            }
            db.commit()
            branch_id, pos1_id, pos2_id = branch.id, pos1.id, pos2.id

        headers = {
            key: {"Authorization": "Bearer " + token}
            for key, token in tokens.items()
        }
        opened1 = self.client.post(
            "/api/cash-registers", headers=headers["admin_pos1"],
            json={"opening_float": "50.00"},
        )
        opened2 = self.client.post(
            "/api/cash-registers", headers=headers["admin_pos2"],
            json={"opening_float": "70.00"},
        )
        self.assertEqual(opened1.status_code, 201, opened1.text)
        self.assertEqual(opened2.status_code, 201, opened2.text)
        self.assertNotEqual(opened1.json()["id"], opened2.json()["id"])
        self.assertEqual(opened1.json()["branch_id"], branch_id)
        self.assertEqual(opened1.json()["pos_id"], pos1_id)
        self.assertEqual(opened2.json()["pos_id"], pos2_id)

        current1 = self.client.get("/api/cash-registers/current", headers=headers["admin_pos1"])
        current2 = self.client.get("/api/cash-registers/current", headers=headers["admin_pos2"])
        self.assertEqual(current1.json()["id"], opened1.json()["id"])
        self.assertEqual(current2.json()["id"], opened2.json()["id"])

        product = self.client.post("/api/products", headers=headers["admin_pos1"], json={
            "sku": "SCOPE-PDV-PROD-01", "description": "Produto com estoque compartilhado",
            "sale_price": "12.00",
        })
        self.assertEqual(product.status_code, 201, product.text)
        product_id = product.json()["id"]
        incoming = self.client.post(
            f"/api/products/{product_id}/inventory/movements",
            headers=headers["admin_pos1"],
            json={"direction": "IN", "quantity": "5.000", "unit_cost": "6.0000"},
        )
        self.assertEqual(incoming.status_code, 201, incoming.text)
        self.assertEqual(incoming.json()["branch_id"], branch_id)
        self.assertEqual(incoming.json()["pos_id"], pos1_id)

        wrong_register_movement = self.client.post(
            f"/api/cash-registers/{opened2.json()['id']}/movements",
            headers=headers["admin_pos1"],
            json={"movement_type": "SUPRIMENTO", "amount": "5.00"},
        )
        self.assertEqual(wrong_register_movement.status_code, 404)
        right_register_movement = self.client.post(
            f"/api/cash-registers/{opened2.json()['id']}/movements",
            headers=headers["admin_pos2"],
            json={"movement_type": "SUPRIMENTO", "amount": "5.00"},
        )
        self.assertEqual(right_register_movement.status_code, 201, right_register_movement.text)
        self.assertEqual(right_register_movement.json()["pos_id"], pos2_id)

        sale_payload = {
            "idempotency_key": "sale-pos-scope-0001",
            "items": [{"product_id": product_id, "quantity": "1.000", "discount": "0.00"}],
            "payments": [{"method": "DINHEIRO", "amount": "12.00"}],
        }
        sale = self.client.post("/api/sales", headers=headers["admin_pos2"], json=sale_payload)
        self.assertEqual(sale.status_code, 201, sale.text)
        self.assertEqual(sale.json()["branch_id"], branch_id)
        self.assertEqual(sale.json()["pos_id"], pos2_id)

        operator_pos1_sales = self.client.get("/api/sales", headers=headers["operator_pos1"])
        operator_pos2_sales = self.client.get("/api/sales", headers=headers["operator_pos2"])
        self.assertEqual(operator_pos1_sales.status_code, 200, operator_pos1_sales.text)
        self.assertEqual(operator_pos2_sales.status_code, 200, operator_pos2_sales.text)
        self.assertNotIn(sale.json()["id"], {item["id"] for item in operator_pos1_sales.json()})
        self.assertIn(sale.json()["id"], {item["id"] for item in operator_pos2_sales.json()})

        wrong_close = self.client.post(
            f"/api/cash-registers/{opened2.json()['id']}/close",
            headers=headers["admin_pos1"],
        )
        self.assertEqual(wrong_close.status_code, 404)
        close1 = self.client.post(
            f"/api/cash-registers/{opened1.json()['id']}/close",
            headers=headers["admin_pos1"],
        )
        close2 = self.client.post(
            f"/api/cash-registers/{opened2.json()['id']}/close",
            headers=headers["admin_pos2"],
        )
        self.assertEqual(close1.status_code, 200, close1.text)
        self.assertEqual(close2.status_code, 200, close2.text)

        stock = self.client.get(f"/api/products/{product_id}/stock", headers=headers["admin_pos1"])
        self.assertEqual(stock.json()["quantity"], "4.000")
        movements = self.client.get(
            f"/api/products/{product_id}/inventory/movements",
            headers=headers["admin_pos1"],
        )
        self.assertEqual(movements.status_code, 200, movements.text)
        outgoing = next(item for item in movements.json() if item["direction"] == "OUT")
        self.assertEqual(outgoing["branch_id"], branch_id)
        self.assertEqual(outgoing["pos_id"], pos2_id)

    def test_purchase_can_be_received_partially_across_branches(self):
        from sqlalchemy import select
        from backend.app.database import SessionLocal
        from backend.app.models import Company, Branch, PointOfSale, User, UserBranchAccess
        from backend.app.security import issue_context_token

        with SessionLocal() as db:
            if db.get(Company, "empresa-a") is None:
                db.add(Company(id="empresa-a", display_name="Empresa A", active=True))
                db.flush()
            admin = db.scalar(select(User).where(
                User.company_id == "empresa-a", User.username == "admin"
            ))
            branch1 = Branch(company_id="empresa-a", code="REC-01", name="Filial Recebimento 1")
            branch2 = Branch(company_id="empresa-a", code="REC-02", name="Filial Recebimento 2")
            db.add_all([branch1, branch2])
            db.flush()
            pos1 = PointOfSale(company_id="empresa-a", branch_id=branch1.id, code="REC-PDV-01", name="Recebimento 1")
            pos2 = PointOfSale(company_id="empresa-a", branch_id=branch2.id, code="REC-PDV-02", name="Recebimento 2")
            db.add_all([pos1, pos2])
            db.flush()
            for branch in (branch1, branch2):
                db.add(UserBranchAccess(
                    company_id="empresa-a", user_id=admin.id, branch_id=branch.id,
                    granted_by_user_id=admin.id, reason="Teste de recebimento em filiais",
                    created_at=datetime.now(timezone.utc),
                ))
            token1 = issue_context_token(admin, branch1, pos1, db)
            token2 = issue_context_token(admin, branch2, pos2, db)
            db.commit()
            branch1_id, branch2_id = branch1.id, branch2.id
            pos1_id, pos2_id = pos1.id, pos2.id

        headers1 = {"Authorization": "Bearer " + token1}
        headers2 = {"Authorization": "Bearer " + token2}
        supplier = self.client.post("/api/suppliers", headers=headers1, json={
            "name": "Fornecedor Recebimento Parcial"
        })
        self.assertEqual(supplier.status_code, 201, supplier.text)
        product = self.client.post("/api/products", headers=headers1, json={
            "sku": "REC-PARCIAL-001", "description": "Produto com recebimento em etapas"
        })
        self.assertEqual(product.status_code, 201, product.text)
        product_id = product.json()["id"]
        purchase = self.client.post("/api/purchases", headers=headers1, json={
            "supplier_id": supplier.json()["id"],
            "number": "PED-REC-PARCIAL-001",
            "items": [{
                "product_id": product_id,
                "quantity": "10.000",
                "unit_cost": "8.5000",
            }],
        })
        self.assertEqual(purchase.status_code, 201, purchase.text)
        purchase_id = purchase.json()["id"]
        purchase_item_id = purchase.json()["items"][0]["id"]

        first = self.client.post(
            f"/api/purchases/{purchase_id}/receive",
            headers=headers1,
            json={"items": [{"purchase_item_id": purchase_item_id, "quantity": "4.000"}],
                  "notes": "Primeira entrega", "idempotency_key": "rec-parcial-stage-0001"},
        )
        self.assertEqual(first.status_code, 200, first.text)
        retry_first = self.client.post(
            f"/api/purchases/{purchase_id}/receive",
            headers=headers1,
            json={"items": [{"purchase_item_id": purchase_item_id, "quantity": "4.000"}],
                  "notes": "Primeira entrega", "idempotency_key": "rec-parcial-stage-0001"},
        )
        self.assertEqual(retry_first.status_code, 200, retry_first.text)
        self.assertEqual(len(retry_first.json()["receipts"]), 1)
        retry_stock = self.client.get(f"/api/products/{product_id}/stock", headers=headers1)
        self.assertEqual(retry_stock.json()["quantity"], "4.000")
        self.assertEqual(first.json()["status"], "PARTIALLY_RECEIVED")
        self.assertEqual(first.json()["items"][0]["received_quantity"], "4.000")
        self.assertEqual(first.json()["items"][0]["remaining_quantity"], "6.000")
        self.assertEqual(first.json()["receipts"][0]["branch_id"], branch1_id)
        self.assertEqual(first.json()["receipts"][0]["pos_id"], pos1_id)

        second = self.client.post(
            f"/api/purchases/{purchase_id}/receive",
            headers=headers2,
            json={"items": [{"purchase_item_id": purchase_item_id, "quantity": "3.000"}],
                  "notes": "Entrega na segunda filial", "idempotency_key": "rec-parcial-stage-0002"},
        )
        self.assertEqual(second.status_code, 200, second.text)
        self.assertEqual(second.json()["status"], "PARTIALLY_RECEIVED")
        self.assertEqual(second.json()["items"][0]["received_quantity"], "7.000")
        self.assertEqual(second.json()["items"][0]["remaining_quantity"], "3.000")
        self.assertEqual(second.json()["receipts"][1]["branch_id"], branch2_id)
        self.assertEqual(second.json()["receipts"][1]["pos_id"], pos2_id)

        over_receipt = self.client.post(
            f"/api/purchases/{purchase_id}/receive",
            headers=headers1,
            json={"items": [{"purchase_item_id": purchase_item_id, "quantity": "4.000"}],
                  "idempotency_key": "rec-parcial-stage-0003"},
        )
        self.assertEqual(over_receipt.status_code, 409, over_receipt.text)
        unchanged = self.client.get(f"/api/products/{product_id}/stock", headers=headers1)
        self.assertEqual(unchanged.json()["quantity"], "7.000")

        final_receipt = self.client.post(
            f"/api/purchases/{purchase_id}/receive",
            headers=headers1,
        )
        self.assertEqual(final_receipt.status_code, 200, final_receipt.text)
        self.assertEqual(final_receipt.json()["status"], "RECEIVED")
        self.assertEqual(final_receipt.json()["items"][0]["received_quantity"], "10.000")
        self.assertEqual(final_receipt.json()["items"][0]["remaining_quantity"], "0.000")
        self.assertEqual(len(final_receipt.json()["receipts"]), 3)
        self.assertEqual(
            [row["branch_id"] for row in final_receipt.json()["receipts"]],
            [branch1_id, branch2_id, branch1_id],
        )

        stock = self.client.get(f"/api/products/{product_id}/stock", headers=headers2)
        self.assertEqual(stock.json()["quantity"], "10.000")
        movements = self.client.get(
            f"/api/products/{product_id}/inventory/movements",
            headers=headers1,
        )
        self.assertEqual(movements.status_code, 200, movements.text)
        self.assertEqual(len(movements.json()), 3)
        self.assertEqual(
            [row["pos_id"] for row in movements.json()],
            [pos1_id, pos2_id, pos1_id],
        )

        audit = self.client.get(f"/api/purchases/{purchase_id}/audit", headers=headers1)
        self.assertEqual(audit.status_code, 200, audit.text)
        self.assertEqual(
            [row["action"] for row in audit.json()],
            ["RECEIPT_PARTIAL", "RECEIPT_PARTIAL", "RECEIPT_COMPLETED"],
        )

    def test_operator_cannot_manage_purchases(self):
        from backend.app.database import SessionLocal
        from backend.app.models import User
        from backend.app.security import hash_password

        with SessionLocal() as db:
            db.add(User(
                company_id="empresa-a",
                username="operador-compras-restrito",
                password_hash=hash_password("senha-operador-compras"),
                role="operator",
            ))
            db.commit()
        login = self.client.post("/api/auth/login", json={
            "company_id": "empresa-a",
            "username": "operador-compras-restrito",
            "password": "senha-operador-compras",
        })
        self.assertEqual(login.status_code, 200, login.text)
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}
        listed = self.client.get("/api/purchases", headers=headers)
        self.assertEqual(listed.status_code, 403)
        created = self.client.post("/api/purchases", headers=headers, json={
            "supplier_id": 1,
            "number": "PED-OPERADOR-NEGADO",
            "items": [{"product_id": 1, "quantity": "1.000", "unit_cost": "1.0000"}],
        })
        self.assertEqual(created.status_code, 403)
        received = self.client.post("/api/purchases/1/receive", headers=headers)
        self.assertEqual(received.status_code, 403)

    def test_cash_close_requires_owner_admin_reason_for_other_employee(self):
        from sqlalchemy import select
        from backend.app.database import SessionLocal
        from backend.app.models import Company, Branch, PointOfSale, User, UserBranchAccess
        from backend.app.security import hash_password, issue_context_token

        with SessionLocal() as db:
            if db.get(Company, "empresa-a") is None:
                db.add(Company(id="empresa-a", display_name="Empresa A", active=True))
                db.flush()
            admin = db.scalar(select(User).where(
                User.company_id == "empresa-a", User.username == "admin"
            ))
            operator = User(
                company_id="empresa-a", username="operador-fechamento",
                password_hash=hash_password("senha-operador-fechamento"), role="operator",
            )
            db.add(operator)
            db.flush()
            branch = Branch(company_id="empresa-a", code="CLOSE-01", name="Filial Fechamento")
            db.add(branch)
            db.flush()
            pos = PointOfSale(
                company_id="empresa-a", branch_id=branch.id,
                code="CLOSE-PDV-01", name="PDV Fechamento",
            )
            db.add(pos)
            db.flush()
            for target in (admin, operator):
                db.add(UserBranchAccess(
                    company_id="empresa-a", user_id=target.id, branch_id=branch.id,
                    granted_by_user_id=admin.id, reason="Teste de fechamento autorizado",
                    created_at=datetime.now(timezone.utc),
                ))
            admin_token = issue_context_token(admin, branch, pos, db)
            operator_token = issue_context_token(operator, branch, pos, db)
            db.commit()

        admin_headers = {"Authorization": "Bearer " + admin_token}
        operator_headers = {"Authorization": "Bearer " + operator_token}

        operator_open = self.client.post(
            "/api/cash-registers", headers=operator_headers,
            json={"opening_float": "30.00"},
        )
        self.assertEqual(operator_open.status_code, 201, operator_open.text)
        register_id = operator_open.json()["id"]

        missing_reason = self.client.post(
            f"/api/cash-registers/{register_id}/close",
            headers=admin_headers,
        )
        self.assertEqual(missing_reason.status_code, 422, missing_reason.text)

        authorized_close = self.client.post(
            f"/api/cash-registers/{register_id}/close",
            headers=admin_headers,
            json={"reason": "Funcionário ausente, fechamento autorizado pelo proprietário."},
        )
        self.assertEqual(authorized_close.status_code, 200, authorized_close.text)
        self.assertEqual(authorized_close.json()["closed_by"], "admin")
        self.assertEqual(
            authorized_close.json()["close_reason"],
            "Funcionário ausente, fechamento autorizado pelo proprietário.",
        )

        admin_open = self.client.post(
            "/api/cash-registers", headers=admin_headers,
            json={"opening_float": "40.00"},
        )
        self.assertEqual(admin_open.status_code, 201, admin_open.text)
        denied_operator_close = self.client.post(
            f"/api/cash-registers/{admin_open.json()['id']}/close",
            headers=operator_headers,
        )
        self.assertEqual(denied_operator_close.status_code, 403, denied_operator_close.text)

        own_close = self.client.post(
            f"/api/cash-registers/{admin_open.json()['id']}/close",
            headers=admin_headers,
        )
        self.assertEqual(own_close.status_code, 200, own_close.text)
        self.assertIsNone(own_close.json()["close_reason"])

    def test_operator_can_read_catalog_but_cannot_adjust_stock_or_manage_admin_modules(self):
        from backend.app.database import SessionLocal
        from backend.app.models import User
        from backend.app.security import hash_password

        product = self.client.post("/api/products", headers=self.tokens["empresa-a"], json={
            "sku": "OPERATOR-READ-001", "description": "Consulta de operador"
        })
        self.assertEqual(product.status_code, 201, product.text)
        product_id = product.json()["id"]

        with SessionLocal() as db:
            db.add(User(
                company_id="empresa-a", username="operador-catalogo",
                password_hash=hash_password("senha-operador-catalogo"), role="operator",
            ))
            db.commit()
        login = self.client.post("/api/auth/login", json={
            "company_id": "empresa-a", "username": "operador-catalogo",
            "password": "senha-operador-catalogo",
        })
        self.assertEqual(login.status_code, 200, login.text)
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        permission_response = self.client.get("/api/auth/permissions", headers=headers)
        self.assertEqual(permission_response.status_code, 200, permission_response.text)
        operator_permissions = set(permission_response.json()["permissions"])
        self.assertIn("product.read", operator_permissions)
        self.assertIn("sale.create", operator_permissions)
        self.assertNotIn("inventory.adjust", operator_permissions)
        self.assertNotIn("purchase.receive", operator_permissions)
        self.assertNotIn("payable.pay", operator_permissions)

        self.assertEqual(self.client.get("/api/products", headers=headers).status_code, 200)
        self.assertEqual(self.client.get(f"/api/products/{product_id}", headers=headers).status_code, 200)
        self.assertEqual(self.client.get(f"/api/products/{product_id}/stock", headers=headers).status_code, 200)
        self.assertEqual(self.client.get(
            f"/api/products/{product_id}/inventory/movements", headers=headers
        ).status_code, 200)
        self.assertEqual(self.client.get(
            f"/api/products/{product_id}/applications", headers=headers
        ).status_code, 200)
        self.assertEqual(self.client.get("/api/sales", headers=headers).status_code, 200)

        adjustment = self.client.post(
            f"/api/products/{product_id}/inventory/movements",
            headers=headers,
            json={"direction": "IN", "quantity": "1.000", "unit_cost": "2.0000"},
        )
        self.assertEqual(adjustment.status_code, 403)
        supplier_list = self.client.get("/api/suppliers", headers=headers)
        self.assertEqual(supplier_list.status_code, 403)
        supplier_create = self.client.post(
            "/api/suppliers", headers=headers, json={"name": "Fornecedor sem permissão"}
        )
        self.assertEqual(supplier_create.status_code, 403)
        discount_limits = self.client.get("/api/users/discount-limits", headers=headers)
        self.assertEqual(discount_limits.status_code, 403)
        report = self.client.get("/api/reports/sales", headers=headers)
        self.assertEqual(report.status_code, 403)
        application_create = self.client.post(
            f"/api/products/{product_id}/applications",
            headers=headers,
            json={"vehicle_make": "Fiat", "vehicle_model": "Siena", "year_start": 2008, "year_end": 2010},
        )
        self.assertEqual(application_create.status_code, 403)

    def test_owner_can_grant_and_revoke_employee_permissions_with_session_invalidation(self):
        from backend.app.database import SessionLocal
        from backend.app.models import User
        from backend.app.security import hash_password

        with SessionLocal() as db:
            owner = User(
                company_id="empresa-a", username="owner-permission-ui",
                password_hash=hash_password("owner-permission-pass"), role="owner",
            )
            target = User(
                company_id="empresa-a", username="operator-permission-ui",
                password_hash=hash_password("operator-permission-pass"), role="operator",
            )
            db.add_all([owner, target])
            db.commit()
            target_id = target.id
            owner_id = owner.id

        owner_login = self.client.post("/api/auth/login", json={
            "company_id": "empresa-a", "username": "owner-permission-ui",
            "password": "owner-permission-pass",
        })
        target_login = self.client.post("/api/auth/login", json={
            "company_id": "empresa-a", "username": "operator-permission-ui",
            "password": "operator-permission-pass",
        })
        self.assertEqual(owner_login.status_code, 200, owner_login.text)
        self.assertEqual(target_login.status_code, 200, target_login.text)
        owner_headers = {"Authorization": "Bearer " + owner_login.json()["access_token"]}
        target_headers = {"Authorization": "Bearer " + target_login.json()["access_token"]}

        users = self.client.get("/api/users", headers=owner_headers)
        self.assertEqual(users.status_code, 200, users.text)
        self.assertTrue(any(row["id"] == target_id for row in users.json()))
        catalog = self.client.get("/api/permissions/catalog", headers=owner_headers)
        self.assertEqual(catalog.status_code, 200, catalog.text)
        self.assertIn("inventory.adjust", catalog.json()["permissions"])

        before = self.client.get(f"/api/users/{target_id}/permissions", headers=owner_headers)
        self.assertEqual(before.status_code, 200, before.text)
        old_version = before.json()["permissions_version"]
        self.assertNotIn("inventory.adjust", before.json()["effective_permissions"])

        admin_denied = self.client.post(
            f"/api/users/{target_id}/permissions",
            headers=self.tokens["empresa-a"],
            json={"permission_code": "inventory.adjust", "reason": "Tentativa sem perfil OWNER"},
        )
        self.assertEqual(admin_denied.status_code, 403)

        granted = self.client.post(
            f"/api/users/{target_id}/permissions",
            headers=owner_headers,
            json={"permission_code": "inventory.adjust", "reason": "Responsável pelo inventário da filial"},
        )
        self.assertEqual(granted.status_code, 201, granted.text)
        self.assertGreater(granted.json()["permissions_version"], old_version)
        stale = self.client.get("/api/auth/permissions", headers=target_headers)
        self.assertEqual(stale.status_code, 401)

        refreshed_login = self.client.post("/api/auth/login", json={
            "company_id": "empresa-a", "username": "operator-permission-ui",
            "password": "operator-permission-pass",
        })
        refreshed_headers = {"Authorization": "Bearer " + refreshed_login.json()["access_token"]}
        after_grant = self.client.get("/api/auth/permissions", headers=refreshed_headers)
        self.assertIn("inventory.adjust", after_grant.json()["permissions"])

        revoked = self.client.request(
            "DELETE",
            f"/api/users/{target_id}/permissions/inventory.adjust",
            headers=owner_headers,
            json={"reason": "Ajuste de estoque voltou a ser restrito ao responsável"},
        )
        self.assertEqual(revoked.status_code, 200, revoked.text)
        stale_after_revoke = self.client.get("/api/auth/permissions", headers=refreshed_headers)
        self.assertEqual(stale_after_revoke.status_code, 401)

        final_login = self.client.post("/api/auth/login", json={
            "company_id": "empresa-a", "username": "operator-permission-ui",
            "password": "operator-permission-pass",
        })
        final_headers = {"Authorization": "Bearer " + final_login.json()["access_token"]}
        final_permissions = self.client.get("/api/auth/permissions", headers=final_headers)
        self.assertNotIn("inventory.adjust", final_permissions.json()["permissions"])

        from sqlalchemy import select
        from backend.app.models import AuthorizationAudit
        with SessionLocal() as db:
            actions = list(db.scalars(select(AuthorizationAudit.action).where(
                AuthorizationAudit.actor_user_id == owner_id
            )))
        self.assertIn("permission.grant", actions)
        self.assertIn("permission.revoke", actions)


    def test_owner_permission_endpoints_enforce_tenant_and_owner_boundaries(self):
        from backend.app.database import SessionLocal
        from backend.app.models import User
        from backend.app.security import hash_password

        with SessionLocal() as db:
            owner = User(
                company_id="empresa-a", username="owner-boundary",
                password_hash=hash_password("owner-boundary-pass"), role="owner",
            )
            foreign_target = User(
                company_id="empresa-b", username="foreign-target",
                password_hash=hash_password("foreign-target-pass"), role="operator",
            )
            same_company_owner = User(
                company_id="empresa-a", username="second-owner",
                password_hash=hash_password("second-owner-pass"), role="owner",
            )
            db.add_all([owner, foreign_target, same_company_owner])
            db.commit()
            owner_id = owner.id
            foreign_target_id = foreign_target.id
            same_company_owner_id = same_company_owner.id

        owner_login = self.client.post("/api/auth/login", json={
            "company_id": "empresa-a", "username": "owner-boundary",
            "password": "owner-boundary-pass",
        })
        self.assertEqual(owner_login.status_code, 200, owner_login.text)
        headers = {"Authorization": "Bearer " + owner_login.json()["access_token"]}

        foreign_read = self.client.get(
            f"/api/users/{foreign_target_id}/permissions", headers=headers
        )
        self.assertEqual(foreign_read.status_code, 404)
        foreign_grant = self.client.post(
            f"/api/users/{foreign_target_id}/permissions",
            headers=headers,
            json={"permission_code": "inventory.adjust", "reason": "Teste de isolamento"},
        )
        self.assertEqual(foreign_grant.status_code, 404)
        foreign_revoke = self.client.request(
            "DELETE",
            f"/api/users/{foreign_target_id}/permissions/inventory.adjust",
            headers=headers,
            json={"reason": "Teste de isolamento"},
        )
        self.assertEqual(foreign_revoke.status_code, 404)

        owner_read = self.client.get(
            f"/api/users/{same_company_owner_id}/permissions", headers=headers
        )
        self.assertEqual(owner_read.status_code, 200, owner_read.text)
        self.assertIn("inventory.adjust", owner_read.json()["effective_permissions"])

        owner_grant = self.client.post(
            f"/api/users/{same_company_owner_id}/permissions",
            headers=headers,
            json={"permission_code": "inventory.adjust", "reason": "Teste de proteção OWNER"},
        )
        self.assertEqual(owner_grant.status_code, 409)
        owner_revoke = self.client.request(
            "DELETE",
            f"/api/users/{same_company_owner_id}/permissions/inventory.adjust",
            headers=headers,
            json={"reason": "Teste de proteção OWNER"},
        )
        self.assertEqual(owner_revoke.status_code, 409)

    def test_permission_scoped_selection_data_is_company_limited(self):
        from backend.app.database import SessionLocal
        from backend.app.models import User
        from backend.app.security import hash_password
        from backend.app.authorization import grant_permission

        with SessionLocal() as db:
            owner = db.query(User).filter_by(
                company_id="empresa-a", username="owner-fixture"
            ).one()
            operator = User(
                company_id="empresa-a", username="operator-selection",
                password_hash=hash_password("selection-pass"), role="operator",
            )
            db.add(operator)
            db.flush()
            grant_permission(db, owner, operator, "purchase.create",
                             "Acesso ao cadastro de compras para teste")
            grant_permission(db, owner, operator, "payable.create",
                             "Acesso ao lançamento financeiro para teste")
            db.commit()

        login = self.client.post("/api/auth/login", json={
            "company_id": "empresa-a", "username": "operator-selection",
            "password": "selection-pass",
        })
        self.assertEqual(login.status_code, 200, login.text)
        headers = {"Authorization": "Bearer " + login.json()["access_token"]}

        product_a = self.client.post("/api/products", headers=self.tokens["empresa-a"], json={
            "sku": "SELECTION-A-01", "description": "Produto da empresa A",
        })
        product_b = self.client.post("/api/products", headers=self.tokens["empresa-b"], json={
            "sku": "SELECTION-B-01", "description": "Produto da empresa B",
        })
        supplier_a = self.client.post("/api/suppliers", headers=self.tokens["empresa-a"], json={
            "name": "Fornecedor seleção A",
        })
        supplier_b = self.client.post("/api/suppliers", headers=self.tokens["empresa-b"], json={
            "name": "Fornecedor seleção B",
        })
        self.assertEqual(product_a.status_code, 201, product_a.text)
        self.assertEqual(product_b.status_code, 201, product_b.text)
        self.assertEqual(supplier_a.status_code, 201, supplier_a.text)
        self.assertEqual(supplier_b.status_code, 201, supplier_b.text)

        products = self.client.get("/api/selection/products", headers=headers)
        suppliers = self.client.get("/api/selection/suppliers", headers=headers)
        self.assertEqual(products.status_code, 200, products.text)
        self.assertEqual(suppliers.status_code, 200, suppliers.text)
        self.assertIn(product_a.json()["id"], [item["id"] for item in products.json()])
        self.assertNotIn(product_b.json()["id"], [item["id"] for item in products.json()])
        self.assertIn(supplier_a.json()["id"], [item["id"] for item in suppliers.json()])
        self.assertNotIn(supplier_b.json()["id"], [item["id"] for item in suppliers.json()])

        with SessionLocal() as db:
            denied_user = User(
                company_id="empresa-b", username="operator-selection-denied",
                password_hash=hash_password("denied-pass"), role="operator",
            )
            db.add(denied_user)
            db.commit()

        denied_login = self.client.post("/api/auth/login", json={
            "company_id": "empresa-b", "username": "operator-selection-denied",
            "password": "denied-pass",
        })
        self.assertEqual(denied_login.status_code, 200, denied_login.text)
        denied_headers = {"Authorization": "Bearer " + denied_login.json()["access_token"]}
        denied = self.client.get("/api/selection/suppliers", headers=denied_headers)
        self.assertEqual(denied.status_code, 403)



    def test_csv_preview_import_and_initial_stock(self):
        csv_content = (
            "sku;descricao;codigo_barras;preco_venda;saldo_inicial;custo_unitario;marca;unidade\n"
            "OLEO-CSV-001;Óleo 15W40 1L;789000000001;29,90;10;18,50;Havoline;UN\n"
            "FILTRO-CSV-001;Filtro de óleo;789000000002;15,00;4;8,25;Tecfil;UN\n"
        )
        headers = self.tokens["owner"]
        preview = self.client.post("/api/products/import-preview", headers=headers, json={"csv_content": csv_content})
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(preview.json()["valid_rows"], 2)
        self.assertEqual(preview.json()["error_count"], 0)
        imported = self.client.post("/api/products/import", headers=headers, json={"csv_content": csv_content})
        self.assertEqual(imported.status_code, 201, imported.text)
        self.assertEqual(imported.json()["created_count"], 2)
        self.assertEqual(imported.json()["initial_stock_movements"], 2)
        products = self.client.get("/api/products", headers=headers).json()
        oil = next(item for item in products if item["sku"] == "OLEO-CSV-001")
        stock = self.client.get(f"/api/products/{oil['id']}/stock", headers=headers)
        self.assertEqual(stock.status_code, 200, stock.text)
        self.assertEqual(stock.json()["quantity"], "10.000")

    def test_csv_duplicate_sku_rejects_entire_batch(self):
        headers = self.tokens["owner"]
        csv_content = (
            "sku;description;sale_price\n"
            "DUP-CSV-001;Produto A;10,00\n"
            "DUP-CSV-001;Produto B;20,00\n"
        )
        preview = self.client.post("/api/products/import-preview", headers=headers, json={"csv_content": csv_content})
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(preview.json()["error_count"], 1)
        rejected = self.client.post("/api/products/import", headers=headers, json={"csv_content": csv_content})
        self.assertEqual(rejected.status_code, 422)
        products = self.client.get("/api/products", headers=headers).json()
        self.assertFalse(any(item["sku"] == "DUP-CSV-001" for item in products))

    def test_csv_import_requires_explicit_permission(self):
        csv_content = "sku,description,sale_price\nDENIED-CSV-001,Produto,10.00\n"
        response = self.client.post(
            "/api/products/import-preview", headers=self.tokens["empresa-a"], json={"csv_content": csv_content}
        )
        self.assertEqual(response.status_code, 403)



    def test_manual_sale_stays_pending_without_stock_movement_then_reconciles_once(self):
        headers = self.tokens["owner"]
        opened = self.client.get("/api/cash-registers/current", headers=headers)
        self.assertEqual(opened.status_code, 200, opened.text)
        if opened.json().get("status") == "CLOSED":
            opened = self.client.post("/api/cash-registers", headers=headers, json={"opening_float":"0.00"})
            self.assertEqual(opened.status_code, 201, opened.text)
        product = self.client.post("/api/products", headers=headers, json={
            "sku":"DIVERSOS-TEST-01", "description":"Produto conciliado", "sale_price":"10.00"
        })
        product_id = product.json()["id"]
        self.client.post(f"/api/products/{product_id}/inventory/movements", headers=headers, json={
            "direction":"IN", "quantity":"5.000", "unit_cost":"4.0000"
        })
        entry = self.client.post("/api/manual-sales", headers=headers, json={
            "idempotency_key":"diversos-teste-idem-001", "amount":"20.00"
        })
        self.assertEqual(entry.status_code, 201, entry.text)
        self.assertEqual(entry.json()["status"], "PENDING_IDENTIFICATION")
        duplicate = self.client.post("/api/manual-sales", headers=headers, json={
            "idempotency_key":"diversos-teste-idem-001", "amount":"20.00"
        })
        self.assertEqual(duplicate.status_code, 201, duplicate.text)
        self.assertEqual(duplicate.json()["id"], entry.json()["id"])
        conflicting_retry = self.client.post("/api/manual-sales", headers=headers, json={
            "idempotency_key":"diversos-teste-idem-001", "amount":"21.00"
        })
        self.assertEqual(conflicting_retry.status_code, 409, conflicting_retry.text)
        stock = self.client.get(f"/api/products/{product_id}/stock", headers=headers)
        self.assertEqual(stock.json()["quantity"], "5.000")
        reconciled = self.client.post(f"/api/manual-sales/{entry.json()['id']}/reconcile",
            headers=headers, json={
                "items":[
                    {"product_id":product_id,"quantity":"1.000"},
                    {"product_id":product_id,"quantity":"1.000"}
                ],
                "reason":"Identificação conferida no papel."
            })
        self.assertEqual(reconciled.status_code, 200, reconciled.text)
        self.assertEqual(reconciled.json()["status"], "RECONCILED")
        self.assertEqual(len(reconciled.json()["identified_items"]), 1)
        self.assertEqual(reconciled.json()["identified_items"][0]["quantity"], "2.000")
        stock = self.client.get(f"/api/products/{product_id}/stock", headers=headers)
        self.assertEqual(stock.json()["quantity"], "3.000")
        repeated = self.client.post(f"/api/manual-sales/{entry.json()['id']}/reconcile",
            headers=headers, json={
                "items":[{"product_id":product_id,"quantity":"2.000"}],
                "reason":"Tentativa repetida."
            })
        self.assertEqual(repeated.status_code, 409)
        self.client.post(f"/api/cash-registers/{opened.json()['id']}/close", headers=headers)

    def test_manual_sale_discrepancy_requires_owner_approval(self):
        headers = self.tokens["owner"]
        opened = self.client.get("/api/cash-registers/current", headers=headers)
        self.assertEqual(opened.status_code, 200, opened.text)
        if opened.json().get("status") == "CLOSED":
            opened = self.client.post("/api/cash-registers", headers=headers, json={"opening_float":"0.00"})
            self.assertEqual(opened.status_code, 201, opened.text)
        product = self.client.post("/api/products", headers=headers, json={
            "sku":"DIVERSOS-DIFF-01", "description":"Produto diferença", "sale_price":"12.00"
        })
        product_id = product.json()["id"]
        incoming = self.client.post(f"/api/products/{product_id}/inventory/movements", headers=headers, json={
            "direction":"IN", "quantity":"1.000", "unit_cost":"5.0000"
        })
        self.assertEqual(incoming.status_code, 201, incoming.text)
        entry = self.client.post("/api/manual-sales", headers=headers, json={
            "idempotency_key":"diversos-diferenca-001", "amount":"10.00"
        })
        payload = {"items":[{"product_id":product_id,"quantity":"1.000"}],"reason":"Diferença identificada."}
        denied = self.client.post(f"/api/manual-sales/{entry.json()['id']}/reconcile", headers=headers, json=payload)
        self.assertEqual(denied.status_code, 403)
        payload.update({"owner_username":"owner-fixture","owner_password":"owner-fixture-pass"})
        approved = self.client.post(f"/api/manual-sales/{entry.json()['id']}/reconcile", headers=headers, json=payload)
        self.assertEqual(approved.status_code, 200, approved.text)
        self.client.post(f"/api/cash-registers/{opened.json()['id']}/close", headers=headers)


if __name__ == "__main__":
    unittest.main()



