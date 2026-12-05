"""Browser-level homologation for the complete product, supplier, stock and purchase flow."""
import json
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = "http://127.0.0.1:8765"


def wait_for_server(process, timeout=45):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process.poll() is not None:
            raise RuntimeError("Servidor encerrou antes de ficar pronto.")
        try:
            with urllib.request.urlopen(BASE_URL + "/health", timeout=2) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError):
            time.sleep(0.5)
    raise TimeoutError("Servidor não ficou pronto dentro do prazo.")


def main():
    with tempfile.TemporaryDirectory(prefix="autogestao-e2e-") as temp_dir:
        database = Path(temp_dir) / "e2e.sqlite3"
        env = os.environ.copy()
        env.update({
            "PYTHONPATH": str(ROOT),
            "AUTOGESTAO_ENV": "test",
            "AUTOGESTAO_DATABASE_URL": "sqlite:///" + database.as_posix(),
            "AUTOGESTAO_AUTO_CREATE_SCHEMA": "true",
            "AUTOGESTAO_AUTH_SECRET": "e2e-secret-not-for-production",
            "AUTOGESTAO_BOOTSTRAP_COMPANY": "tiger",
            "AUTOGESTAO_BOOTSTRAP_USERNAME": "admin",
            "AUTOGESTAO_BOOTSTRAP_PASSWORD": "E2E-Password-2026!",
        })
        python = os.environ.get("PYTHON", "python")
        subprocess.run(
            [python, "scripts/bootstrap_admin.py"],
            cwd=ROOT, env=env, check=True,
        )
        server = subprocess.Popen(
            [python, "-m", "uvicorn", "backend.app.main:app",
             "--host", "127.0.0.1", "--port", "8765"],
            cwd=ROOT, env=env,
            stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
        )
        try:
            wait_for_server(server)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_page()
                page.goto(BASE_URL, wait_until="networkidle")

                page.get_by_label("Empresa / Código").fill("tiger")
                page.get_by_label("Usuário").fill("admin")
                page.get_by_label("Senha").fill("E2E-Password-2026!")
                page.get_by_role("button", name="Entrar").click()
                page.locator("#app-panel").wait_for(state="visible")

                page.get_by_label("SKU / Código").fill("E2E-PROD-001")
                page.locator("#product-form input[name='barcode']").fill("789000000001")
                page.locator("#product-form").get_by_label("Descrição").fill("Produto E2E")
                page.get_by_label("Marca").fill("Teste")
                page.get_by_label("Categoria").fill("Homologação")
                page.get_by_label("Preço de venda (R$)").fill("20.00")
                page.get_by_role("button", name="Cadastrar produto").click()
                page.get_by_text("Produto cadastrado.").wait_for()
                page.get_by_role("cell", name="E2E-PROD-001").wait_for()

                page.get_by_role("button", name="Fornecedores").click()
                page.get_by_label("Nome").fill("Fornecedor E2E")
                page.get_by_label("CNPJ / CPF").fill("E2E-DOC-001")
                page.get_by_label("Telefone").fill("13999990000")
                page.get_by_role("button", name="Cadastrar fornecedor").click()
                page.get_by_text("Fornecedor cadastrado.").wait_for()
                page.get_by_role("cell", name="Fornecedor E2E").wait_for()

                page.get_by_role("button", name="Estoque").click()
                page.locator("#stock-product").select_option(label="E2E-PROD-001 · Produto E2E")
                page.locator("#stock-form select[name='direction']").select_option("IN")
                page.locator("#stock-form input[name='quantity']").fill("10")
                page.locator("#stock-form input[name='unit_cost']").fill("15")
                page.locator("#stock-form input[name='reference']").fill("E2E-ENTRADA")
                page.get_by_role("button", name="Registrar movimento").click()
                page.get_by_text("Movimento registrado.").wait_for()
                page.get_by_text("Saldo: 10.000 UN").wait_for()

                page.locator("#stock-form select[name='direction']").select_option("OUT")
                page.locator("#stock-form input[name='quantity']").fill("3")
                page.locator("#stock-form input[name='reference']").fill("E2E-SAIDA")
                page.get_by_role("button", name="Registrar movimento").click()
                page.get_by_text("Movimento registrado.").wait_for()
                page.get_by_text("Saldo: 7.000 UN").wait_for()

                page.get_by_role("button", name="Compras").click()
                page.locator("#purchase-supplier").select_option(label="Fornecedor E2E")
                page.get_by_label("Número do pedido").fill("E2E-PED-001")
                page.locator(".purchase-product").select_option(label="E2E-PROD-001 · Produto E2E")
                page.locator(".purchase-quantity").fill("5")
                page.locator(".purchase-unit-cost").fill("18")
                page.get_by_role("button", name="Salvar compra em aberto").click()
                page.get_by_text("Compra E2E-PED-001 salva em aberto").wait_for()
                summary = page.locator(".purchase-details summary")
                summary.filter(has_text="R$ 90,00").wait_for()
                summary.click()
                page.locator(".purchase-details li").filter(has_text="E2E-PROD-001").wait_for()
                purchase_row = page.locator("#purchases-list tr").filter(has_text="E2E-PED-001")
                purchase_row.get_by_role("button", name="Editar").click()
                quantity_input = page.locator("#purchase-items .purchase-quantity")
                page.evaluate("""() => {
                    const input = document.querySelector("#purchase-items .purchase-quantity");
                    window.__purchaseFieldEvents = [];
                    for (const type of ["beforeinput", "input", "change", "focus", "blur"]) {
                        input.addEventListener(type, event => window.__purchaseFieldEvents.push({
                            type, value: input.value, active: document.activeElement === input,
                            time: performance.now()
                        }), true);
                    }
                    const descriptor = Object.getOwnPropertyDescriptor(HTMLInputElement.prototype, "value");
                    Object.defineProperty(input, "value", {
                        configurable: true,
                        get() { return descriptor.get.call(this); },
                        set(value) {
                            window.__purchaseFieldEvents.push({
                                type: "js-value-set", value: String(value),
                                stack: new Error().stack
                            });
                            descriptor.set.call(this, value);
                        }
                    });
                }""")
                quantity_input.fill("6")
                print("Diagnóstico após fill da quantidade:", page.evaluate("""() => { const input = document.querySelector("#purchase-items .purchase-quantity"); return {value: input?.value, outerHTML: input?.outerHTML, disabled: input?.disabled, readOnly: input?.readOnly, active: document.activeElement === input, rows: document.querySelectorAll("#purchase-items .purchase-item-row").length, events: window.__purchaseFieldEvents}; }"""))
                print("Valor lido pelo Playwright após fill:", quantity_input.input_value())
                assert quantity_input.input_value() == "6", quantity_input.input_value()
                page.locator("#purchase-items .purchase-unit-cost").fill("19")
                print("Quantidade após preencher custo:", quantity_input.input_value())
                print("Eventos do campo quantidade:", page.evaluate("window.__purchaseFieldEvents"))
                assert quantity_input.input_value() == "6", quantity_input.input_value()
                page.evaluate("""() => { window.__purchaseSubmitSnapshot = null; document.querySelector("#purchase-form").addEventListener("submit", () => { window.__purchaseSubmitSnapshot = {rows: document.querySelectorAll("#purchase-items .purchase-item-row").length, quantities: Array.from(document.querySelectorAll("#purchase-items .purchase-quantity")).map(input => input.value), costs: Array.from(document.querySelectorAll("#purchase-items .purchase-unit-cost")).map(input => input.value)}; }, true); }""")
                with page.expect_response(
                    lambda response: response.url.endswith("/api/purchases/1")
                    and response.request.method == "PUT"
                ) as update_response_info:
                    page.get_by_role("button", name="Salvar alterações").click()
                update_response = update_response_info.value
                update_request = json.loads(update_response.request.post_data)
                print("Diagnóstico capturado no submit:", page.evaluate("window.__purchaseSubmitSnapshot"))
                print("Payload recebido pelo navegador:", update_request)
                assert update_request["items"][0]["quantity"] == "6", update_request
                assert update_response.ok, update_response.text()
                updated_payload = update_response.json()
                assert str(updated_payload["items"][0]["quantity"]) == "6.000", updated_payload
                page.get_by_text("Compra E2E-PED-001 atualizada em aberto").wait_for()
                purchase_row = page.locator("#purchases-list tr").filter(has_text="E2E-PED-001")
                purchase_row.get_by_role("button", name="Histórico").click()
                page.locator("#purchase-audit").get_by_text("Compra alterada").wait_for()
                audit_details = page.locator("#purchase-audit details")
                audit_details.locator("summary").click()
                audit_text = page.locator("#purchase-audit").inner_text()
                assert '"quantity": "6.000"' in audit_text, audit_text
                assert '"unit_cost": "19.0000"' in audit_text, audit_text
                updated_summary = purchase_row.locator(".purchase-details summary")
                updated_summary.filter(has_text="R$ 114,00").wait_for()
                print("Linha da compra após edição:", purchase_row.inner_text())
                print("Histórico da compra após edição:", audit_text)
                page.get_by_role("button", name="Confirmar recebimento").click()
                page.get_by_text("Compra E2E-PED-001 recebida. Estoque atualizado.").wait_for()
                page.get_by_role("cell", name="Recebida").wait_for()

                page.reload(wait_until="networkidle")
                page.locator("#app-panel").wait_for(state="visible")
                page.get_by_role("button", name="Estoque").click()
                page.get_by_text("Saldo: 13.000 UN").wait_for()
                page.get_by_role("button", name="Compras").click()
                page.get_by_role("cell", name="E2E-PED-001").wait_for()
                page.get_by_role("cell", name="Recebida").wait_for()

                page.get_by_role("button", name="Frente de caixa").click()
                page.locator("#cash-opening-float").fill("100.00")
                page.get_by_role("button", name="Abrir caixa").click()
                page.get_by_text("Caixa aberto.").wait_for()
                page.locator("#pos-product-search").fill("E2E-PROD-001")
                page.locator("#pos-add-form button").click()
                page.get_by_text("Produto adicionado ao carrinho.").wait_for()
                page.locator("#pos-payment-form [name='amount']").wait_for()
                page.locator("#pos-payment-rows .pos-payment-row [name='amount']").fill("10.00")
                page.get_by_role("button", name="Adicionar forma de pagamento").click()
                second_payment = page.locator("#pos-payment-rows .pos-payment-row").nth(1)
                second_payment.locator("[name='method']").select_option("CARTAO")
                second_payment.locator("[name='amount']").fill("10.00")
                second_payment.locator("[name='machine']").fill("Maquininha E2E")
                page.get_by_role("button", name="Finalizar venda").click()
                page.get_by_text("Venda registrada e estoque atualizado.").wait_for()
                page.get_by_text("Venda #1 registrada. Total: R$ 20,00. Operador: admin.").wait_for()
                page.get_by_role("button", name="Estoque").click()
                page.get_by_text("Saldo: 12.000 UN").wait_for()
                browser.close()
        finally:
            server.terminate()
            try:
                server.wait(timeout=10)
            except subprocess.TimeoutExpired:
                server.kill()
                server.wait(timeout=5)


if __name__ == "__main__":
    main()
