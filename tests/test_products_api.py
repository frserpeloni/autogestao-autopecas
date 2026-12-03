import os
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
        os.environ["AUTOGESTAO_AUTH_SECRET"] = "test-secret-for-unit-tests-only"
        from backend.app.main import app
        from backend.app.database import SessionLocal
        from backend.app.models import User
        from backend.app.security import hash_password
        cls.client = TestClient(app)
        cls.client.__enter__()
        with SessionLocal() as db:
            db.add_all([
                User(company_id="empresa-a", username="admin", password_hash=hash_password("senha-a"), role="admin"),
                User(company_id="empresa-b", username="admin", password_hash=hash_password("senha-b"), role="admin"),
                User(company_id="empresa-c", username="admin", password_hash=hash_password("senha-c"), role="admin"),
            ])
            db.commit()
        cls.tokens = {}
        for company, password in [("empresa-a","senha-a"),("empresa-b","senha-b"),("empresa-c","senha-c")]:
            response = cls.client.post("/api/auth/login", json={"company_id":company,"username":"admin","password":password})
            if response.status_code != 200:
                raise AssertionError(response.text)
            cls.tokens[company] = {"Authorization":"Bearer " + response.json()["access_token"]}

    @classmethod
    def tearDownClass(cls):
        cls.client.__exit__(None, None, None)
        from backend.app.database import engine
        engine.dispose()
        cls.temp.cleanup()
        for key in ("AUTOGESTAO_DATABASE_URL","AUTOGESTAO_AUTO_CREATE_SCHEMA","AUTOGESTAO_AUTH_SECRET"):
            os.environ.pop(key, None)

    def test_products_require_authentication(self):
        response = self.client.get("/api/products")
        self.assertEqual(response.status_code, 401)

    def test_create_and_list_product_is_company_scoped(self):
        payload = {"sku":"FREIO-001","description":"Pastilha de freio"}
        created = self.client.post("/api/products", headers=self.tokens["empresa-a"], json=payload)
        self.assertEqual(created.status_code, 201, created.text)
        product_id = created.json()["id"]
        same = self.client.get("/api/products", headers=self.tokens["empresa-a"])
        other = self.client.get("/api/products", headers=self.tokens["empresa-b"])
        self.assertEqual(len(same.json()), 1)
        self.assertEqual(other.json(), [])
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


if __name__ == "__main__":
    unittest.main()
