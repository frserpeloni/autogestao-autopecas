import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient


class ProductCsvImportApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        os.environ["AUTOGESTAO_DATABASE_URL"] = "sqlite:///" + str(Path(cls.temp.name) / "csv_import.sqlite3").replace("\\\\", "/")
        os.environ["AUTOGESTAO_AUTO_CREATE_SCHEMA"] = "true"
        os.environ["AUTOGESTAO_AUTH_SECRET"] = "test-secret-for-csv-import-32-bytes"
        from backend.app.main import app
        from backend.app.database import SessionLocal
        from backend.app.models import User
        from backend.app.security import hash_password
        cls.client = TestClient(app)
        cls.client.__enter__()
        with SessionLocal() as db:
            db.add_all([
                User(company_id="csv-company", username="owner", password_hash=hash_password("owner-pass"), role="owner"),
                User(company_id="csv-company", username="admin", password_hash=hash_password("admin-pass"), role="admin"),
            ])
            db.commit()
        cls.tokens = {}
        for username, password in (("owner", "owner-pass"), ("admin", "admin-pass")):
            response = cls.client.post("/api/auth/login", json={
                "company_id": "csv-company", "username": username, "password": password
            })
            if response.status_code != 200:
                raise AssertionError(response.text)
            cls.tokens[username] = {"Authorization": "Bearer " + response.json()["access_token"]}

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        from backend.app.database import engine
        engine.dispose()
        cls.temp.cleanup()
        for key in ("AUTOGESTAO_DATABASE_URL", "AUTOGESTAO_AUTO_CREATE_SCHEMA", "AUTOGESTAO_AUTH_SECRET"):
            os.environ.pop(key, None)

    def test_preview_and_import_products_with_initial_stock(self):
        csv_content = (
            "sku;descricao;codigo_barras;preco_venda;saldo_inicial;custo_unitario;marca;unidade\\n"
            "OLEO-001;Óleo 15W40 1L;789000000001;29,90;10;18,50;Havoline;UN\\n"
            "FILTRO-001;Filtro de óleo;789000000002;15,00;4;8,25;Tecfil;UN\\n"
        )
        headers = self.tokens["owner"]
        preview = self.client.post("/api/products/import-preview", headers=headers, json={"csv_content": csv_content})
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(preview.json()["valid_rows"], 2)
        self.assertEqual(preview.json()["error_count"], 0)
        self.assertEqual(len(preview.json()["preview"]), 2)

        imported = self.client.post("/api/products/import", headers=headers, json={"csv_content": csv_content})
        self.assertEqual(imported.status_code, 201, imported.text)
        self.assertEqual(imported.json()["created_count"], 2)
        self.assertEqual(imported.json()["initial_stock_movements"], 2)
        products = self.client.get("/api/products", headers=headers).json()
        oil = next(item for item in products if item["sku"] == "OLEO-001")
        stock = self.client.get(f"/api/products/{oil['id']}/stock", headers=headers)
        self.assertEqual(stock.status_code, 200, stock.text)
        self.assertEqual(stock.json()["quantity"], "10.000")

    def test_duplicate_sku_blocks_entire_import(self):
        csv_content = (
            "sku;description;sale_price\\n"
            "DUP-001;Produto A;10,00\\n"
            "DUP-001;Produto B;20,00\\n"
        )
        headers = self.tokens["owner"]
        preview = self.client.post("/api/products/import-preview", headers=headers, json={"csv_content": csv_content})
        self.assertEqual(preview.status_code, 200, preview.text)
        self.assertEqual(preview.json()["error_count"], 1)
        rejected = self.client.post("/api/products/import", headers=headers, json={"csv_content": csv_content})
        self.assertEqual(rejected.status_code, 422)
        products = self.client.get("/api/products", headers=headers).json()
        self.assertFalse(any(item["sku"] == "DUP-001" for item in products))

    def test_existing_sku_blocks_import_without_partial_writes(self):
        headers = self.tokens["owner"]
        existing = self.client.post("/api/products", headers=headers, json={
            "sku": "EXIST-001", "description": "Produto existente", "sale_price": "5.00"
        })
        self.assertEqual(existing.status_code, 201, existing.text)
        csv_content = "sku,description,sale_price\\nEXIST-001,Duplicado,10.00\\nNEW-001,Novo,20.00\\n"
        rejected = self.client.post("/api/products/import", headers=headers, json={"csv_content": csv_content})
        self.assertEqual(rejected.status_code, 422)
        products = self.client.get("/api/products", headers=headers).json()
        self.assertFalse(any(item["sku"] == "NEW-001" for item in products))

    def test_import_permission_is_required(self):
        csv_content = "sku,description,sale_price\\nPERM-001,Produto,10.00\\n"
        response = self.client.post(
            "/api/products/import-preview", headers=self.tokens["admin"], json={"csv_content": csv_content}
        )
        self.assertEqual(response.status_code, 403)


if __name__ == "__main__":
    unittest.main()
