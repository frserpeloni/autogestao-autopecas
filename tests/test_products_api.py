import os
import tempfile
import unittest
from pathlib import Path

from fastapi.testclient import TestClient


class ProductApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        os.environ["AUTOGESTAO_DATABASE_URL"] = (
            "sqlite:///" + str(Path(cls.temp.name) / "api_test.sqlite3").replace("\\", "/")
        )
        os.environ["AUTOGESTAO_AUTO_CREATE_SCHEMA"] = "true"
        from backend.app.main import app
        cls.client = TestClient(app)
        cls.client.__enter__()

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        cls.temp.cleanup()
        os.environ.pop("AUTOGESTAO_DATABASE_URL", None)
        os.environ.pop("AUTOGESTAO_AUTO_CREATE_SCHEMA", None)

    def test_create_and_list_product_is_company_scoped(self):
        payload = {"sku": "FREIO-001", "description": "Pastilha de freio"}
        created = self.client.post("/api/products", headers={"X-Company-ID": "empresa-a"}, json=payload)
        self.assertEqual(created.status_code, 201, created.text)
        product_id = created.json()["id"]

        same_company = self.client.get("/api/products", headers={"X-Company-ID": "empresa-a"})
        other_company = self.client.get("/api/products", headers={"X-Company-ID": "empresa-b"})
        self.assertEqual(len(same_company.json()), 1)
        self.assertEqual(other_company.json(), [])

        hidden = self.client.get(
            f"/api/products/{product_id}", headers={"X-Company-ID": "empresa-b"}
        )
        self.assertEqual(hidden.status_code, 404)

    def test_duplicate_sku_is_rejected_per_company(self):
        payload = {"sku": "OLEO-001", "description": "Óleo motor"}
        first = self.client.post("/api/products", headers={"X-Company-ID": "empresa-c"}, json=payload)
        second = self.client.post("/api/products", headers={"X-Company-ID": "empresa-c"}, json=payload)
        self.assertEqual(first.status_code, 201)
        self.assertEqual(second.status_code, 409)


if __name__ == "__main__":
    unittest.main()
