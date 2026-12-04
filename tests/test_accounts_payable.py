import os
import tempfile
import unittest
from pathlib import Path
from fastapi.testclient import TestClient

class AccountsPayableTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        os.environ["AUTOGESTAO_DATABASE_URL"] = "sqlite:///" + str(Path(cls.temp.name) / "payables.sqlite3").replace("\\", "/")
        os.environ["AUTOGESTAO_AUTO_CREATE_SCHEMA"] = "true"
        os.environ["AUTOGESTAO_AUTH_SECRET"] = "payables-test-secret"
        from backend.app.main import app
        from backend.app.database import SessionLocal
        from backend.app.models import User
        from backend.app.security import hash_password
        cls.client = TestClient(app)
        cls.client.__enter__()
        with SessionLocal() as db:
            db.add_all([
                User(company_id="pay-a", username="admin", password_hash=hash_password("pass-a"), role="admin"),
                User(company_id="pay-b", username="admin", password_hash=hash_password("pass-b"), role="admin"),
                User(company_id="pay-a", username="operador", password_hash=hash_password("oper-pass"), role="operator"),
            ])
            db.commit()
        cls.headers = {}
        for company, password in [("pay-a", "pass-a"), ("pay-b", "pass-b")]:
            login = cls.client.post("/api/auth/login", json={"company_id": company, "username": "admin", "password": password})
            cls.headers[company] = {"Authorization": "Bearer " + login.json()["access_token"]}
        login = cls.client.post("/api/auth/login", json={"company_id": "pay-a", "username": "operador", "password": "oper-pass"})
        cls.operator_headers = {"Authorization": "Bearer " + login.json()["access_token"]}

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        from backend.app.database import engine
        engine.dispose()
        cls.temp.cleanup()
        for key in ("AUTOGESTAO_DATABASE_URL", "AUTOGESTAO_AUTO_CREATE_SCHEMA", "AUTOGESTAO_AUTH_SECRET"):
            os.environ.pop(key, None)

    def test_manual_payable_lifecycle_and_company_isolation(self):
        supplier = self.client.post("/api/suppliers", headers=self.headers["pay-a"], json={"name": "Fornecedor Financeiro"})
        self.assertEqual(supplier.status_code, 201, supplier.text)
        created = self.client.post("/api/finance/payables", headers=self.headers["pay-a"], json={
            "supplier_id": supplier.json()["id"], "description": "Boleto de peças",
            "document_number": "BOL-001", "amount": "325.90", "due_date": "2026-12-20"
        })
        self.assertEqual(created.status_code, 201, created.text)
        item = created.json()
        self.assertEqual(item["status"], "OPEN")
        self.assertEqual(item["amount"], "325.90")
        foreign = self.client.get("/api/finance/payables", headers=self.headers["pay-b"])
        self.assertEqual(foreign.status_code, 200)
        self.assertEqual(foreign.json(), [])
        denied = self.client.post(f"/api/finance/payables/{item['id']}/pay",
            headers=self.operator_headers, json={"payment_method": "PIX"})
        self.assertEqual(denied.status_code, 403)
        paid = self.client.post(f"/api/finance/payables/{item['id']}/pay",
            headers=self.headers["pay-a"], json={"payment_method": "PIX"})
        self.assertEqual(paid.status_code, 200, paid.text)
        self.assertEqual(paid.json()["status"], "PAID")
        self.assertEqual(paid.json()["payment_method"], "PIX")
        duplicate = self.client.post(f"/api/finance/payables/{item['id']}/pay",
            headers=self.headers["pay-a"], json={"payment_method": "PIX"})
        self.assertEqual(duplicate.status_code, 409)

    def test_purchase_does_not_create_payable_automatically(self):
        headers = self.headers["pay-a"]
        supplier = self.client.post("/api/suppliers", headers=headers, json={"name": "Fornecedor Sem Integração"})
        product = self.client.post("/api/products", headers=headers, json={"sku": "FIN-001", "description": "Produto teste"})
        purchase = self.client.post("/api/purchases", headers=headers, json={
            "supplier_id": supplier.json()["id"], "number": "COMPRA-SEM-FIN",
            "items": [{"product_id": product.json()["id"], "quantity": "1.000", "unit_cost": "50.0000"}]
        })
        self.assertEqual(purchase.status_code, 201, purchase.text)
        payables = self.client.get("/api/finance/payables", headers=headers)
        self.assertEqual(payables.status_code, 200)
        self.assertEqual(payables.json(), [])
