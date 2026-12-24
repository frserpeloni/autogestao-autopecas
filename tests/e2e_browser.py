"""Browser-level homologation for operational context switching and commercial flows."""
import os
import subprocess
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
BASE_URL = os.environ.get("AUTOGESTAO_BASE_URL", "http://127.0.0.1:8765")


def wait_for_server(process, timeout=45):
    deadline = time.time() + timeout
    while time.time() < deadline:
        if process is not None and process.poll() is not None:
            raise RuntimeError("Servidor encerrou antes de ficar pronto.")
        try:
            with urllib.request.urlopen(BASE_URL + "/health", timeout=2) as response:
                if response.status == 200:
                    return
        except (urllib.error.URLError, TimeoutError):
            time.sleep(0.5)
    raise TimeoutError("Servidor não ficou pronto dentro do prazo.")


def seed_operational_context(python, env):
    seed_code = """
from datetime import datetime, timezone
from sqlalchemy import select
from backend.app.database import Base, engine, SessionLocal
from backend.app.models import Company, User, Branch, PointOfSale, UserBranchAccess
from backend.app.authorization import grant_permission, has_permission
from backend.app.security import hash_password

Base.metadata.create_all(bind=engine)
with SessionLocal() as db:
    company = db.get(Company, "tiger")
    if company is None:
        company = Company(id="tiger", display_name="Tiger Auto Peças", active=True)
        db.add(company)
        db.flush()
    user = db.scalar(select(User).where(User.company_id == "tiger", User.username == "admin"))
    for code, branch_name, pos_code, pos_name in (
        ("01", "Matriz", "PDV-01", "Balcão 1"),
        ("02", "Filial 2", "PDV-02", "Balcão 2"),
    ):
        branch = db.scalar(select(Branch).where(Branch.company_id == "tiger", Branch.code == code))
        if branch is None:
            branch = Branch(company_id="tiger", code=code, name=branch_name)
            db.add(branch)
            db.flush()
        pos = db.scalar(select(PointOfSale).where(
            PointOfSale.company_id == "tiger",
            PointOfSale.branch_id == branch.id,
            PointOfSale.code == pos_code,
        ))
        if pos is None:
            pos = PointOfSale(
                company_id="tiger", branch_id=branch.id,
                code=pos_code, name=pos_name,
            )
            db.add(pos)
            db.flush()
        access = db.scalar(select(UserBranchAccess).where(
            UserBranchAccess.company_id == "tiger",
            UserBranchAccess.user_id == user.id,
            UserBranchAccess.branch_id == branch.id,
            UserBranchAccess.revoked_at.is_(None),
        ))
        if access is None:
            db.add(UserBranchAccess(
                company_id="tiger", user_id=user.id, branch_id=branch.id,
                granted_by_user_id=user.id, reason="Fixture E2E",
                created_at=datetime.now(timezone.utc),
            ))
    owner = db.scalar(select(User).where(User.company_id == "tiger", User.username == "owner-e2e"))
    if owner is None:
        owner = User(company_id="tiger", username="owner-e2e", password_hash=hash_password("Owner-E2E-Password-2026!"), role="owner")
        db.add(owner)
        db.flush()
    if not has_permission(user, db, "inventory.adjust"):
        grant_permission(db, owner, user, "inventory.adjust", "Permissão de ajuste concedida para homologação E2E")
    operator = db.scalar(select(User).where(User.company_id == "tiger", User.username == "operator-e2e"))
    if operator is None:
        operator = User(
            company_id="tiger", username="operator-e2e",
            password_hash=hash_password("Operator-E2E-Password-2026!"), role="operator",
        )
        db.add(operator)
        db.flush()
    operator_access = db.scalar(select(UserBranchAccess).where(
        UserBranchAccess.company_id == "tiger",
        UserBranchAccess.user_id == operator.id,
        UserBranchAccess.branch_id == branch.id,
        UserBranchAccess.revoked_at.is_(None),
    ))
    if operator_access is None:
        db.add(UserBranchAccess(
            company_id="tiger", user_id=operator.id, branch_id=branch.id,
            granted_by_user_id=user.id, reason="Acesso de operador no E2E",
            created_at=datetime.now(timezone.utc),
        ))
    operator = db.scalar(select(User).where(User.company_id == "tiger", User.username == "operator-e2e"))
    if operator is None:
        operator = User(company_id="tiger", username="operator-e2e",
                        password_hash=hash_password("Operator-E2E-Password-2026!"), role="operator")
        db.add(operator)
        db.flush()
    primary_branch = db.scalar(select(Branch).where(Branch.company_id == "tiger", Branch.code == "01"))
    operator_access = db.scalar(select(UserBranchAccess).where(
        UserBranchAccess.company_id == "tiger", UserBranchAccess.user_id == operator.id,
        UserBranchAccess.branch_id == primary_branch.id, UserBranchAccess.revoked_at.is_(None),
    ))
    if operator_access is None:
        db.add(UserBranchAccess(company_id="tiger", user_id=operator.id, branch_id=primary_branch.id,
                                granted_by_user_id=user.id, reason="Acesso de operador no E2E",
                                created_at=datetime.now(timezone.utc)))
    db.commit()
"""
    subprocess.run([python, "-c", seed_code], cwd=ROOT, env=env, check=True)


def main():
    external_server = os.environ.get("AUTOGESTAO_E2E_EXTERNAL_SERVER") == "1"
    with tempfile.TemporaryDirectory(prefix="autogestao-e2e-") as temp_dir:
        env = os.environ.copy()
        python = os.environ.get("PYTHON", "python")
        server_log = None
        server = None
        if external_server:
            if not env.get("AUTOGESTAO_DATABASE_URL") or not env.get("PYTHONPATH"):
                raise RuntimeError("O modo de servidor instalado exige AUTOGESTAO_DATABASE_URL e PYTHONPATH.")
            seed_operational_context(python, env)
        else:
            database = Path(temp_dir) / "e2e.sqlite3"
            env.update({
                "PYTHONPATH": str(ROOT),
                "AUTOGESTAO_ENV": "test",
                "AUTOGESTAO_DATABASE_URL": "sqlite:///" + database.as_posix(),
                "AUTOGESTAO_AUTO_CREATE_SCHEMA": "true",
                "AUTOGESTAO_AUTH_SECRET": "e2e-secret-not-for-production-32bytes",
                "AUTOGESTAO_BOOTSTRAP_COMPANY": "tiger",
                "AUTOGESTAO_BOOTSTRAP_USERNAME": "admin",
                "AUTOGESTAO_BOOTSTRAP_PASSWORD": "E2E-Password-2026!",
            })
            subprocess.run(
                [python, "-m", "alembic", "upgrade", "head"],
                cwd=ROOT, env=env, check=True,
            )
            subprocess.run(
                [python, "scripts/bootstrap_admin.py"],
                cwd=ROOT, env=env, check=True,
            )
            seed_operational_context(python, env)
            server_log_path = Path(temp_dir) / "server.log"
            server_log = server_log_path.open("w", encoding="utf-8")
            server = subprocess.Popen(
                [python, "-m", "uvicorn", "backend.app.main:app",
                 "--host", "127.0.0.1", "--port", "8765"],
                cwd=ROOT, env=env,
                stdout=server_log, stderr=subprocess.STDOUT, text=True,
            )
        try:
            wait_for_server(server)
            with sync_playwright() as playwright:
                browser = playwright.chromium.launch()
                page = browser.new_page()
                browser_diagnostics = []
                page.on("console", lambda message: browser_diagnostics.append(
                    {"type": "console", "level": message.type, "text": message.text}
                ) if message.type == "error" else None)
                page.on("pageerror", lambda error: browser_diagnostics.append(
                    {"type": "pageerror", "text": str(error)}
                ))
                page.on("request", lambda request: browser_diagnostics.append(
                    {"type": "request", "method": request.method, "url": request.url}
                ) if any(path in request.url for path in ("/api/auth/context", "/api/auth/permissions", "/api/cash-registers/current")) else None)
                page.on("requestfinished", lambda request: browser_diagnostics.append(
                    {"type": "requestfinished", "url": request.url}
                ) if "/api/cash-registers/current" in request.url else None)
                page.on("requestfailed", lambda request: browser_diagnostics.append(
                    {"type": "requestfailed", "url": request.url, "failure": request.failure}
                ))
                page.on("response", lambda response: browser_diagnostics.append(
                    {"type": "response", "status": response.status, "url": response.url}
                ) if any(path in response.url for path in (
                    "/api/auth/permissions", "/api/auth/contexts", "/api/auth/context",
                    "/api/products", "/api/suppliers", "/api/purchases", "/api/cash-registers"
                )) else None)
                page.goto(BASE_URL, wait_until="networkidle")

                page.get_by_label("Empresa / Código").fill("tiger")
                page.get_by_label("Usuário").fill("admin")
                page.get_by_label("Senha").fill("E2E-Password-2026!")
                page.get_by_role("button", name="Entrar").click()
                page.locator("#context-panel").wait_for(state="visible")
                page.locator("#context-branch").select_option(label="01 · Matriz")
                page.locator("#context-pos").select_option(label="PDV-01 · Balcão 1")
                page.get_by_role("button", name="Entrar no PDV").click()
                page.locator("#app-panel").wait_for(state="visible")
                print("E2E_STEP login_admin_and_enter_pos=PASS", flush=True)

                page.get_by_label("SKU / Código").fill("E2E-PROD-001")
                page.locator("#product-form input[name='barcode']").fill("789000000001")
                page.locator("#product-form").get_by_label("Descrição").fill("Produto E2E")
                page.get_by_label("Marca").fill("Teste")
                page.get_by_label("Categoria").fill("Homologação")
                page.get_by_label("Preço de venda (R$)").fill("20.00")
                page.get_by_role("button", name="Cadastrar produto").click()
                page.get_by_text("Produto cadastrado.").wait_for()
                page.get_by_role("cell", name="E2E-PROD-001").wait_for()
                print("E2E_STEP product_registration=PASS", flush=True)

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
                page.get_by_role("button", name="Confirmar recebimento").click()
                page.locator("#purchase-receive-items .purchase-receive-quantity").fill("2")
                page.get_by_role("button", name="Confirmar quantidades recebidas").click()
                page.get_by_text("Recebimento parcial da compra E2E-PED-001 registrado.").wait_for()
                page.get_by_role("button", name="Receber saldo").click()
                page.locator("#purchase-receive-items .purchase-receive-quantity").wait_for()
                page.get_by_role("button", name="Confirmar quantidades recebidas").click()
                page.get_by_text("Compra E2E-PED-001 totalmente recebida.").wait_for()
                page.get_by_role("cell", name="Recebida").wait_for()

                page.reload(wait_until="networkidle")
                try:
                    page.locator("#app-panel").wait_for(state="visible", timeout=30000)
                except Exception:
                    diagnostics = page.evaluate("""() => ({
                      notice: document.querySelector("#notice")?.innerText || "",
                      loginClass: document.querySelector("#login-panel")?.className || "",
                      contextClass: document.querySelector("#context-panel")?.className || "",
                      appClass: document.querySelector("#app-panel")?.className || "",
                      tokenPresent: !!localStorage.getItem("autogestao_token"),
                      context: localStorage.getItem("autogestao_context"),
                      startupTokenPresent: !!window.__autogestaoStartupToken,
                      permissions: window.__autogestaoPermissions || null
                    })""")
                    print("E2E_RELOAD_DIAGNOSTICS:", diagnostics, flush=True)
                    print("E2E_BROWSER_EVENTS:", browser_diagnostics, flush=True)
                    raise
                page.get_by_role("button", name="Estoque").click()
                page.get_by_text("Saldo: 12.000 UN").wait_for()
                page.get_by_role("button", name="Compras").click()
                page.get_by_role("cell", name="E2E-PED-001").wait_for()
                page.get_by_role("cell", name="Recebida").wait_for()

                page.get_by_role("button", name="Frente de caixa").click()
                page.locator("#cash-opening-float").fill("100.00")
                page.get_by_role("button", name="Abrir caixa").click()
                page.get_by_text("Caixa aberto.").wait_for()
                print("E2E_STEP cash_opening=PASS", flush=True)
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
                print("E2E_STEP sale_and_two_payments=PASS", flush=True)
                page.get_by_role("button", name="Estoque").click()
                page.get_by_text("Saldo: 11.000 UN").wait_for()

                page.get_by_role("button", name="Frente de caixa").click()
                page.once("dialog", lambda dialog: dialog.accept())
                page.get_by_role("button", name="Fechar caixa").click()
                page.get_by_text("Fechamento registrado.").wait_for()
                page.get_by_text("Fechamento do caixa #1").wait_for()
                print("E2E_STEP cash_closing=PASS", flush=True)
                previous_context_token = page.evaluate("localStorage.getItem('autogestao_token')")
                page.get_by_role("button", name="Trocar filial / PDV").click()
                page.locator("#context-panel").wait_for(state="visible")
                page.locator("#context-branch").select_option(label="02 · Filial 2")
                page.locator("#context-pos").select_option(label="PDV-02 · Balcão 2")
                page.get_by_role("button", name="Entrar no PDV").click()
                try:
                    page.get_by_text("Empresa: tiger | Filial: Filial 2 | PDV: Balcão 2").wait_for(timeout=15000)
                except Exception:
                    diagnostics = page.evaluate("""() => ({
                      notice: document.querySelector("#notice")?.innerText || "",
                      contextResult: document.querySelector("#context-result")?.innerText || "",
                      contextPanelClass: document.querySelector("#context-panel")?.className || "",
                      appPanelClass: document.querySelector("#app-panel")?.className || "",
                      activeContext: document.querySelector("#active-context")?.innerText || "",
                      refreshTrace: window.__autogestaoRefreshTrace || [],
                      apiTrace: window.__autogestaoApiTrace || [],
                      permissions: window.__autogestaoPermissions || [],
                      selectedBranch: document.querySelector("#context-branch")?.selectedOptions?.[0]?.text || "",
                      selectedPos: document.querySelector("#context-pos")?.selectedOptions?.[0]?.text || "",
                      savedContext: localStorage.getItem("autogestao_context"),
                      tokenPayload: (() => { try { return JSON.parse(atob(localStorage.getItem("autogestao_token").split(".")[0].replace(/-/g, "+").replace(/_/g, "/"))); } catch { return null; } })()
                    })""")
                    print("E2E_CONTEXT_SWITCH_DIAGNOSTICS:", diagnostics, flush=True)
                    print("E2E_CONTEXT_SWITCH_EVENTS:", browser_diagnostics, flush=True)
                    raise

                previous_token = page.evaluate("localStorage.getItem('autogestao_token')")
                previous_token_status = page.evaluate(
                    """async token => {
                      const response = await fetch('/api/auth/permissions', {
                        headers: { Authorization: 'Bearer ' + token }
                      });
                      return response.status;
                    }""",
                    previous_context_token,
                )
                assert previous_token_status == 401, (
                    "Token anterior deveria ser revogado após a troca de filial/PDV, "
                    f"recebeu HTTP {previous_token_status}"
                )
                page.get_by_role("button", name="Sair").click()
                page.locator("#login-panel").wait_for(state="visible")
                status = page.evaluate(
                    """async token => {
                      const response = await fetch('/api/auth/contexts', {
                        headers: { Authorization: 'Bearer ' + token }
                      });
                      return response.status;
                    }""",
                    previous_token,
                )
                assert status == 401, f"Token deveria estar revogado, recebeu HTTP {status}"

                page.get_by_label("Empresa / Código").fill("tiger")
                page.get_by_label("Usuário").fill("operator-e2e")
                page.get_by_label("Senha").fill("Operator-E2E-Password-2026!")
                page.get_by_role("button", name="Entrar").click()
                page.locator("#context-panel").wait_for(state="visible")
                page.locator("#context-branch").select_option(label="01 · Matriz")
                page.locator("#context-pos").select_option(label="PDV-01 · Balcão 1")
                page.get_by_role("button", name="Entrar no PDV").click()
                page.locator("#app-panel").wait_for(state="visible")
                for tab in ("products", "stock", "pos", "sales"):
                    page.locator(f'nav button[data-tab="{tab}"]').wait_for(state="visible")
                for tab in ("suppliers", "purchases", "discounts", "payables"):
                    assert not page.locator(f'nav button[data-tab="{tab}"]').is_visible()
                for selector in ("#product-form", "#stock-form", "#supplier-form", "#purchase-form",
                                  "#discount-limit-form", "#payable-form", "#cash-close-reason"):
                    assert not page.locator(selector).is_visible()
                browser.close()
        finally:
            if server is not None and server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)
            if server_log is not None and not server_log.closed:
                server_log.flush()
                server_log.close()


if __name__ == "__main__":
    main()
