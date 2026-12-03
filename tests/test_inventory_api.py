import unittest
from decimal import Decimal
from fastapi.testclient import TestClient

class InventoryApiTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        from tests.test_products_api import ProductApiTests
        cls.client = ProductApiTests.client
        cls.headers = ProductApiTests.tokens["empresa-a"]

    def test_stock_in_out_and_history(self):
        product = self.client.post("/api/products", headers=self.headers, json={
            "sku":"ESTOQUE-TESTE-01","description":"Filtro de óleo","unit":"UN"
        })
        self.assertEqual(product.status_code, 201, product.text)
        product_id = product.json()["id"]
        incoming = self.client.post(f"/api/products/{product_id}/inventory/movements", headers=self.headers, json={
            "direction":"IN","quantity":"10.000","unit_cost":"12.5000","reference":"NF-100"
        })
        self.assertEqual(incoming.status_code, 201, incoming.text)
        outgoing = self.client.post(f"/api/products/{product_id}/inventory/movements", headers=self.headers, json={
            "direction":"OUT","quantity":"3.000","reference":"VENDA-1"
        })
        self.assertEqual(outgoing.status_code, 201, outgoing.text)
        stock = self.client.get(f"/api/products/{product_id}/stock", headers=self.headers)
        self.assertEqual(stock.status_code, 200, stock.text)
        self.assertEqual(Decimal(stock.json()["quantity"]), Decimal("7.000"))
        history = self.client.get(f"/api/products/{product_id}/inventory/movements", headers=self.headers)
        self.assertEqual(len(history.json()), 2)

    def test_stock_prevents_negative_balance(self):
        product = self.client.post("/api/products", headers=self.headers, json={
            "sku":"ESTOQUE-TESTE-02","description":"Pastilha de freio"
        })
        product_id = product.json()["id"]
        response = self.client.post(f"/api/products/{product_id}/inventory/movements", headers=self.headers, json={
            "direction":"OUT","quantity":"1.000"
        })
        self.assertEqual(response.status_code, 409)

    def test_stock_is_company_scoped(self):
        product = self.client.post("/api/products", headers=self.headers, json={
            "sku":"ESTOQUE-TESTE-03","description":"Correia"
        })
        product_id = product.json()["id"]
        other_headers = __import__("tests.test_products_api", fromlist=["ProductApiTests"]).ProductApiTests.tokens["empresa-b"]
        response = self.client.get(f"/api/products/{product_id}/stock", headers=other_headers)
        self.assertEqual(response.status_code, 404)

if __name__ == "__main__":
    unittest.main()
