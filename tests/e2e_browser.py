"""Browser-level homologation for the operational context and commercial flow."""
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
    branch = db.scalar(select(Branch).where(Branch.company_id == "tiger", Branch.code == "01"))
    if branch is None:
        branch = Branch(company_id="tiger", code="01", name="Matriz")
        db.add(branch)
        db.flush()
    pos = db.scalar(select(PointOfSale).where(PointOfSale.company_id == "tiger", PointOfSale.branch_id == branch.id, PointOfSale.code == "PDV-01"))
    if pos is None:
        pos = PointOfSale(company_id="tiger", branch_id=branch.id, code="PDV-01", name="Balcão 1")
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
    # A segunda filial e o segundo PDV são necessários para testar a troca
    # real de contexto. O usuário admin recebe acesso explícito à filial.
    second_branch = db.scalar(select(Branch).where(
        Branch.company_id == "tiger", Branch.code == "02"
    ))
    if second_branch is None:
        second_branch = Branch(company_id="tiger", code="02", name="Filial 2")
        db.add(second_branch)
        db.flush()
    second_pos = db.scalar(select(PointOfSale).where(
        PointOfSale.company_id == "tiger",
        PointOfSale.branch_id == second_branch.id,
        PointOfSale.code == "PDV-02",
    ))
    if second_pos is None:
        second_pos = PointOfSale(
            company_id="tiger", branch_id=second_branch.id,
            code="PDV-02", name="Balcão 2",
        )
        db.add(second_pos)
        db.flush()
    second_access = db.scalar(select(UserBranchAccess).where(
        UserBranchAccess.company_id == "tiger",
        UserBranchAccess.user_id == user.id,
        UserBranchAccess.branch_id == second_branch.id,
        UserBranchAccess.revoked_at.is_(None),
    ))
    if second_access is None:
        db.add(UserBranchAccess(
            company_id="tiger", user_id=user.id, branch_id=second_branch.id,
            granted_by_user_id=user.id, reason="Fixture E2E troca de contexto",
            created_at=datetime.now(timezone.utc),
        ))
    owner = db.scalar(select(User).where(User.company_id == "tiger", User.username == "owner-e2e"))
    if owner is None:
        owner = User(
            company_id="tiger", username="owner-e2e",
            password_hash=hash_password("Owner-E2E-Password-2026!"), role="owner",
        )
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
    db.commit()
"""
    subprocess.run([python, "-c", seed_code], cwd=ROOT, env=env, check=True)


def main():
    with tempfile.TemporaryDirectory(prefix="autogestao-e2e-") as temp_dir:
        database = Path(temp_dir) / "e2e.sqlite3"
        env = os.environ.copy()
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
        python = os.environ.get("PYTHON", "python")
        bootstrap_env = env.copy()
        bootstrap_env.pop("PYTHONPATH", None)
        subprocess.run(
            [python, "scripts/bootstrap_admin.py"],
            cwd=ROOT, env=bootstrap_env, check=True,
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

                # Abertura bloqueada seguida de sucesso tardio não pode publicar
                # uma conexão órfã nem deixar o armazenamento em estado inconsistente.
                recovery_page = browser.new_page()
                # IndexedDB não fica disponível em about:blank no Chromium do CI.
                # Executa o teste no mesmo origin HTTP da aplicação.
                recovery_page.goto("http://127.0.0.1:8765/", wait_until="domcontentloaded")
                offline_store_source = (ROOT / "frontend" / "offline-store.js").read_text(encoding="utf-8")
                recovery_page.evaluate("""() => {
                  const originalOpen = indexedDB.open.bind(indexedDB);
                  const request = {};
                  indexedDB.open = () => request;
                  window.__lateOpenRequest = request;
                  window.__originalIndexedDbOpen = originalOpen;
                }""")
                recovery_page.add_script_tag(content=offline_store_source)
                late_open_state = recovery_page.evaluate("""async () => {
                  const pending = window.AutogestaoOfflineStore.list();
                  const request = window.__lateOpenRequest;
                  request.error = new DOMException("Abertura bloqueada", "InvalidStateError");
                  request.onblocked();
                  const failed = await pending;
                  let closed = false;
                  request.result = {
                    objectStoreNames: {contains: () => true},
                    close: () => { closed = true; }
                  };
                  request.onsuccess();
                  return {
                    failed: failed.ok === false,
                    errorMentionsBlocked: failed.error.includes("bloqueada"),
                    lateConnectionClosed: closed
                  };
                }""")
                assert late_open_state == {
                    "failed": True,
                    "errorMentionsBlocked": True,
                    "lateConnectionClosed": True
                }, f"A abertura tardia do IndexedDB não foi descartada: {late_open_state!r}"
                # Falha na primeira abertura deve liberar databasePromise para retry.
                recovery_page.evaluate("""() => {
                  indexedDB.open = window.__originalIndexedDbOpen;
                  const originalOpen = indexedDB.open.bind(indexedDB);
                  const failedRequest = {};
                  let attempts = 0;
                  indexedDB.open = (...args) => {
                    attempts += 1;
                    if (attempts === 1) return failedRequest;
                    return originalOpen(...args);
                  };
                  window.__retryOpenState = {originalOpen, failedRequest, get attempts() { return attempts; }};
                }""")
                failed_open_state = recovery_page.evaluate("""async () => {
                  const pending = window.AutogestaoOfflineStore.list();
                  window.__retryOpenState.failedRequest.error = new DOMException(
                    "Falha simulada de abertura", "UnknownError"
                  );
                  window.__retryOpenState.failedRequest.onerror();
                  const failed = await pending;
                  const retry = await window.AutogestaoOfflineStore.list();
                  return {
                    firstAttemptFailed: failed.ok === false,
                    retrySucceeded: retry.ok === true,
                    attempts: window.__retryOpenState.attempts,
                    retryError: retry.error
                  };
                }""")
                assert failed_open_state["firstAttemptFailed"] and failed_open_state["retrySucceeded"] and failed_open_state["attempts"] == 2, (
                    f"A falha de abertura impediu a nova tentativa do IndexedDB: {failed_open_state!r}"
                )
                recovery_page.close()

                page = browser.new_page()
                page_errors = []
                api_events = []
                page.on("pageerror", lambda error: page_errors.append(str(error)))
                page.on("request", lambda request: api_events.append(
                    {"event": "request", "method": request.method, "url": request.url}
                    if "/api/auth/context" in request.url or "/api/auth/permissions" in request.url
                    else None
                ))

                def capture_permission_request(request):
                    if "/api/users/" in request.url and "/permissions" in request.url or "/api/permissions/" in request.url:
                        api_events.append({
                            "event": "permission_request", "method": request.method,
                            "url": request.url, "post_data": request.post_data,
                        })

                def capture_permission_response(response):
                    if "/api/users/" in response.url and "/permissions" in response.url or "/api/permissions/" in response.url:
                        try:
                            body = response.text()
                        except Exception as error:
                            body = f"<body indisponível: {error}>"
                        api_events.append({
                            "event": "permission_response", "status": response.status,
                            "url": response.url, "body": body,
                        })

                page.on("request", capture_permission_request)
                page.on("response", capture_permission_response)
                page.on("response", lambda response: api_events.append(
                    {"event": "response", "status": response.status, "url": response.url}
                    if "/api/auth/context" in response.url or "/api/auth/permissions" in response.url
                    else None
                ))
                page.on("console", lambda message: api_events.append({
                    "event": "browser_console", "type": message.type, "text": message.text
                }) if message.type == "error" else None)
                page.on("requestfailed", lambda request: api_events.append({
                    "event": "requestfailed", "method": request.method,
                    "url": request.url, "failure": request.failure,
                    "timing": request.timing
                }) if "/api/" in request.url else None)
                page.on("request", lambda request: api_events.append({
                    "event": "cash_request", "method": request.method,
                    "url": request.url, "post_data": request.post_data,
                }) if "/api/cash-registers/" in request.url else None)
                page.on("response", lambda response: api_events.append({
                    "event": "cash_response", "status": response.status,
                    "url": response.url, "body": response.text()
                }) if "/api/cash-registers/" in response.url else None)
                page.on("requestfinished", lambda request: api_events.append({
                    "event": "cash_request_finished", "method": request.method,
                    "url": request.url, "timing": request.timing
                }) if "/api/cash-registers/" in request.url else None)
                page.goto(BASE_URL, wait_until="networkidle")

                # JSON corrompido no contexto salvo não pode derrubar a inicialização.
                page.evaluate("localStorage.setItem('autogestao_context', '{json-invalido')")
                page.reload(wait_until="networkidle")
                assert not page_errors, (
                    "Contexto salvo inválido provocou erro JavaScript: "
                    f"{page_errors!r}"
                )
                page.evaluate("localStorage.removeItem('autogestao_context')")

                page.get_by_label("Empresa / Código").fill("tiger")
                page.locator("#login-form input[name='username']").fill("admin")
                page.locator("#login-form input[name='password']").fill("E2E-Password-2026!")
                page.get_by_role("button", name="Entrar").click()
                page.locator("#context-panel").wait_for(state="visible")
                page.locator("#context-branch").select_option(label="01 · Matriz")
                page.locator("#context-pos").select_option(label="PDV-01 · Balcão 1")
                page.get_by_role("button", name="Entrar no PDV").click()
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
                page.locator("#app-panel").wait_for(state="visible")
                page.get_by_role("button", name="Estoque").click()
                page.get_by_text("Saldo: 12.000 UN").wait_for()
                page.get_by_role("button", name="Compras").click()
                page.get_by_role("cell", name="E2E-PED-001").wait_for()
                page.get_by_role("cell", name="Recebida").wait_for()

                page.get_by_role("button", name="Frente de caixa").click()
                page.locator(".pos-cash-tools summary").click()
                page.locator("#cash-opening-float").fill("100.00")
                page.get_by_role("button", name="Abrir caixa", exact=True).click()
                page.get_by_text("Caixa aberto.").wait_for()
                page.locator("#pos-product-search").fill("E2E-PROD-001")
                page.locator("#pos-add-form button").click()
                page.get_by_text("Produto adicionado ao carrinho.").wait_for()

                # A troca de filial/PDV com itens no carrinho deve ser bloqueada.
                context_change_requests = []
                page.on("request", lambda request: context_change_requests.append(request)
                        if request.url.endswith("/api/auth/context") and request.method == "POST"
                        else None)
                page.get_by_role("button", name="Trocar filial / PDV").click()
                page.locator("#context-panel").wait_for(state="visible")
                page.locator("#context-branch").select_option(label="02 · Filial 2")
                page.locator("#context-pos").select_option(label="PDV-02 · Balcão 2")
                page.get_by_role("button", name="Entrar no PDV").click()
                page.get_by_text("Há itens no carrinho do PDV atual.", exact=False).wait_for()
                assert len(context_change_requests) == 0, (
                    "A troca de contexto não deveria enviar POST com venda em andamento."
                )
                assert "Produto E2E" in page.locator("#pos-cart").inner_text(), (
                    "O carrinho deve ser preservado após bloquear a troca de PDV."
                )
                # Retorna ao mesmo contexto para prosseguir com a venda.
                page.locator("#context-branch").select_option(label="01 · Matriz")
                page.locator("#context-pos").select_option(label="PDV-01 · Balcão 1")
                page.get_by_role("button", name="Entrar no PDV").click()
                page.get_by_text("Contexto operacional selecionado.").wait_for()
                page.locator("#pos-payment-form [name='amount']").wait_for()
                # Divide o total exibido em duas formas de pagamento, sem assumir
                # preço ou quantidade fixos no cenário de homologação.
                import re
                from decimal import Decimal, ROUND_HALF_UP
                total_text = page.locator("#pos-total").inner_text()
                total_match = re.search(r"R\$\s*([\d.]+,\d{2})", total_text)
                assert total_match, f"Total da venda não identificado: {total_text!r}"
                sale_total = Decimal(total_match.group(1).replace(".", "").replace(",", "."))
                first_amount = (sale_total / 2).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)
                second_amount = sale_total - first_amount
                page.get_by_role("button", name="Adicionar outra forma").click()
                payment_rows = page.locator("#pos-payment-rows .pos-payment-row")
                assert payment_rows.count() == 2, "O PDV deve exibir duas linhas de pagamento."
                first_payment = payment_rows.nth(0)
                second_payment = payment_rows.nth(1)
                first_payment.locator("[name='amount']").fill(f"{first_amount:.2f}")
                second_payment.locator("[name='method']").select_option("CARTAO")
                second_payment.locator("[name='amount']").fill(f"{second_amount:.2f}")
                second_payment.locator("[name='machine']").fill("Maquininha E2E")
                entered_amounts = [
                    Decimal(row.locator("[name='amount']").input_value())
                    for row in [first_payment, second_payment]
                ]
                entered_total = sum(entered_amounts, Decimal("0.00"))
                assert entered_total == sale_total, (
                    "Valores do pagamento não correspondem ao total exibido: "
                    f"total={sale_total}; pagamentos={entered_amounts}; soma={entered_total}"
                )
                # Simula perda da resposta depois de o servidor confirmar a venda.
                # A segunda tentativa precisa reutilizar a chave de idempotência e
                # retornar a venda existente sem baixar o estoque novamente.
                sale_attempts = {"count": 0}
                sale_events = []

                def capture_sale_request(request):
                    if request.url.endswith("/api/sales"):
                        sale_events.append({
                            "event": "request",
                            "method": request.method,
                            "post_data": request.post_data,
                        })

                def capture_sale_response(response):
                    if response.url.endswith("/api/sales"):
                        sale_events.append({
                            "event": "response",
                            "status": response.status,
                            "body": response.text(),
                        })

                page.on("request", capture_sale_request)
                page.on("response", capture_sale_response)

                def lose_first_sale_response(route):
                    sale_attempts["count"] += 1
                    if sale_attempts["count"] == 1:
                        fetched = route.fetch()
                        sale_events.append({
                            "event": "simulated_lost_response",
                            "status": fetched.status,
                            "body": fetched.text(),
                        })
                        # O servidor confirmou a venda, mas o gateway devolve erro
                        # HTTP ao navegador. Assim o carrinho permanece e a segunda
                        # tentativa reutiliza a mesma chave de idempotência.
                        route.fulfill(
                            status=502,
                            content_type="application/json",
                            body='{"detail":"Resposta temporariamente indisponível."}',
                        )
                    else:
                        route.continue_()

                page.route("**/api/sales", lose_first_sale_response)
                page.get_by_role("button", name="Confirmar pagamento").click()
                page.wait_for_function(
                    "() => document.querySelector('#notice')?.classList.contains('error')"
                )
                page.get_by_role("button", name="Confirmar pagamento").click()
                try:
                    page.get_by_text("Venda registrada e estoque atualizado.").wait_for(timeout=15000)
                    page.get_by_text("Venda #1 registrada. Total: R$ 20,00. Operador: admin.").wait_for(timeout=15000)
                except Exception as error:
                    notice_error = page.locator("#notice").inner_text()
                    result_text = page.locator("#pos-result").inner_text()
                    server_log.flush()
                    server_output = server_log_path.read_text(encoding="utf-8", errors="replace")
                    raise AssertionError(
                        "Falha na repetição idempotente da venda. "
                        f"tentativas={sale_attempts['count']}; aviso={notice_error!r}; "
                        f"resultado={result_text!r}; eventos_venda={sale_events!r}; "
                        f"eventos_api={api_events!r}; erros_javascript={page_errors!r}; "
                        f"log_servidor={server_output[-12000:]!r}"
                    ) from error
                page.unroute("**/api/sales", lose_first_sale_response)
                assert sale_attempts["count"] == 2, (
                    "A venda deveria ter sido enviada novamente após a resposta perdida."
                )

                page.get_by_role("button", name="Estoque").click()
                page.get_by_text("Saldo: 11.000 UN").wait_for()
                page.get_by_role("button", name="Frente de caixa").click()
                page.once("dialog", lambda dialog: dialog.accept())
                page.get_by_role("button", name="Fechar caixa").click()
                try:
                    page.get_by_text("Fechamento registrado.").wait_for(timeout=10000)
                    page.get_by_text("Fechamento do caixa #1").wait_for(timeout=10000)
                except Exception as error:
                    notice_error = page.locator("#notice").inner_text()
                    result_text = page.locator("#pos-result").inner_text()
                    server.terminate()
                    try:
                        server.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait(timeout=5)
                    server_log.flush()
                    server_log.close()
                    server_output = server_log_path.read_text(encoding="utf-8", errors="replace")
                    raise AssertionError(
                        "Falha no fechamento do caixa. "
                        f"aviso={notice_error!r}; resultado={result_text!r}; "
                        f"eventos_caixa={api_events!r}; erros_javascript={page_errors!r}; "
                        f"log_servidor={server_output[-16000:]!r}"
                    ) from error

                context_previous_token = page.evaluate("localStorage.getItem('autogestao_token')")
                # Simula uma resposta lenta do endpoint de logout. A troca de PDV
                # deve ativar a nova sessão antes de a revogação anterior responder.
                page.evaluate("""() => {
                    const originalFetch = window.fetch.bind(window);
                    window.__autogestaoOriginalFetch = originalFetch;
                    window.fetch = (input, init) => {
                        const url = typeof input === "string" ? input : input.url;
                        if (url.includes("/api/auth/logout")) {
                            return new Promise(resolve => {
                                window.setTimeout(() => resolve(originalFetch(input, init)), 3000);
                            });
                        }
                        return originalFetch(input, init);
                    };
                }""")
                page.get_by_role("button", name="Trocar filial / PDV").click()
                page.locator("#context-panel").wait_for(state="visible")
                page.locator("#context-branch").select_option(label="02 · Filial 2")
                page.locator("#context-pos").select_option(label="PDV-02 · Balcão 2")
                page.get_by_role("button", name="Entrar no PDV").click()
                try:
                    page.get_by_text("Empresa: tiger | Filial: Filial 2 | PDV: Balcão 2").wait_for(timeout=2000)
                except Exception as error:
                    context_diagnostics = {
                        "context_result": page.locator("#context-result").inner_text(),
                        "notice": page.locator("#notice").inner_text(),
                        "active_context": page.locator("#active-context").inner_text(),
                        "branch_options": page.locator("#context-branch").locator("option").all_text_contents(),
                        "selected_branch": page.locator("#context-branch").input_value(),
                        "pos_options": page.locator("#context-pos").locator("option").all_text_contents(),
                        "selected_pos": page.locator("#context-pos").input_value(),
                        "local_context": page.evaluate("localStorage.getItem('autogestao_context')"),
                        "page_errors": page_errors,
                    }
                    server.terminate()
                    try:
                        server.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait(timeout=5)
                    server_log.flush()
                    server_log.close()
                    server_output = server_log_path.read_text(encoding="utf-8", errors="replace")
                    raise AssertionError(
                        "Falha ao confirmar a nova sessão operacional. "
                        f"diagnostico={context_diagnostics!r}; "
                        f"log_servidor={server_output[-20000:]!r}"
                    ) from error
                context_revocation_deadline = time.time() + 7
                context_revoked_status = None
                while time.time() < context_revocation_deadline:
                    context_revoked_status = page.evaluate(
                        """async token => {
                          const response = await fetch('/api/auth/permissions', {
                            headers: { Authorization: 'Bearer ' + token }
                          });
                          return response.status;
                        }""",
                        context_previous_token,
                    )
                    if context_revoked_status == 401:
                        break
                    time.sleep(0.2)
                page.evaluate("""() => {
                    if (window.__autogestaoOriginalFetch) {
                        window.fetch = window.__autogestaoOriginalFetch;
                        delete window.__autogestaoOriginalFetch;
                    }
                }""")
                assert context_revoked_status == 401, (
                    "Token anterior deveria ser revogado após a resposta atrasada, "
                    f"recebeu HTTP {context_revoked_status}"
                )

                logout_token = page.evaluate("localStorage.getItem('autogestao_token')")
                # Logout local deve ser imediato, mesmo se o servidor demorar a revogar.
                page.evaluate("""() => {
                    const originalFetch = window.fetch.bind(window);
                    window.__autogestaoLogoutOriginalFetch = originalFetch;
                    window.fetch = (input, init) => {
                        const url = typeof input === "string" ? input : input.url;
                        if (url.includes("/api/auth/logout")) {
                            return new Promise(resolve => {
                                window.setTimeout(() => resolve(originalFetch(input, init)), 3000);
                            });
                        }
                        return originalFetch(input, init);
                    };
                }""")
                page.get_by_role("button", name="Sair").click()
                page.locator("#login-panel").wait_for(state="visible", timeout=10000)
                try:
                    page.locator("#login-panel").wait_for(state="visible", timeout=2000)
                except Exception as error:
                    logout_diagnostics = page.evaluate("""() => ({
                        login_class: document.querySelector('#login-panel')?.className,
                        app_class: document.querySelector('#app-panel')?.className,
                        context_class: document.querySelector('#context-panel')?.className,
                        token: localStorage.getItem('autogestao_token'),
                        context: localStorage.getItem('autogestao_context'),
                        notice: document.querySelector('#notice')?.innerText
                    })""")
                    raise AssertionError(
                        "Logout local ficou aguardando a resposta do servidor. "
                        f"diagnostico={logout_diagnostics!r}; erros_javascript={page_errors!r}"
                    ) from error
                assert page.evaluate("localStorage.getItem('autogestao_token')") is None, (
                    "Logout deveria limpar o token local imediatamente"
                )
                revoked_status = page.evaluate(
                    """async token => {
                      const deadline = Date.now() + 8000;
                      let status = 0;
                      while (Date.now() < deadline) {
                        const response = await fetch('/api/auth/permissions', {
                          headers: { Authorization: 'Bearer ' + token }
                        });
                        status = response.status;
                        if (status === 401) return status;
                        await new Promise(resolve => setTimeout(resolve, 100));
                      }
                      return status;
                    }""",
                    logout_token,
                )
                page.evaluate("""() => {
                    if (window.__autogestaoLogoutOriginalFetch) {
                        window.fetch = window.__autogestaoLogoutOriginalFetch;
                        delete window.__autogestaoLogoutOriginalFetch;
                    }
                }""")
                assert revoked_status == 401, f"Token deveria ser revogado após logout, recebeu HTTP {revoked_status}"
                page.get_by_label("Empresa / Código").fill("tiger")
                page.locator("#login-form input[name='username']").fill("operator-e2e")
                page.locator("#login-form input[name='password']").fill("Operator-E2E-Password-2026!")
                page.get_by_role("button", name="Entrar").click()
                page.locator("#context-panel").wait_for(state="visible")
                page.locator("#context-branch").select_option(label="01 · Matriz")
                page.locator("#context-pos").select_option(label="PDV-01 · Balcão 1")
                page.get_by_role("button", name="Entrar no PDV").click()
                try:
                    page.locator("#app-panel").wait_for(state="visible", timeout=30000)
                except Exception as error:
                    context_error = page.locator("#context-result").text_content()
                    notice_error = page.locator("#notice").text_content()
                    form_state = page.locator("#context-form").evaluate(
                        """form => ({
                            branch: form.querySelector('#context-branch').value,
                            pos: form.querySelector('#context-pos').value,
                            submitDisabled: form.querySelector('button[type=submit]')?.disabled,
                            valid: form.checkValidity()
                        })"""
                    )
                    server.terminate()
                    try:
                        server.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait(timeout=5)
                    server_log.flush()
                    server_log.close()
                    server_output = server_log_path.read_text(encoding="utf-8", errors="replace")
                    raise AssertionError(
                        "Falha ao ativar contexto do OPERATOR. "
                        f"contexto={context_error!r}; aviso={notice_error!r}; "
                        f"formulario={form_state!r}; eventos_api={api_events!r}; "
                        f"erros_javascript={page_errors!r}; log_servidor={server_output[-12000:]!r}"
                    ) from error
                page.locator('nav button[data-tab="products"]').wait_for(state="visible")
                page.locator('nav button[data-tab="stock"]').wait_for(state="visible")
                page.locator('nav button[data-tab="pos"]').wait_for(state="visible")
                page.locator('nav button[data-tab="sales"]').wait_for(state="visible")
                for tab in ("suppliers", "purchases", "discounts", "payables"):
                    assert not page.locator(f'nav button[data-tab="{tab}"]').is_visible()
                assert not page.locator("#product-form").is_visible()
                assert not page.locator("#stock-form").is_visible()
                assert not page.locator("#supplier-form").is_visible()
                assert not page.locator("#purchase-form").is_visible()
                assert not page.locator("#discount-limit-form").is_visible()
                assert not page.locator("#payable-form").is_visible()
                assert not page.locator("#cash-close-reason").is_visible()
                assert not page.locator('nav button[data-tab="users"]').is_visible()

                page.get_by_role("button", name="Sair").click()
                page.get_by_label("Empresa / Código").fill("tiger")
                page.locator("#login-form input[name='username']").fill("owner-e2e")
                page.locator("#login-form input[name='password']").fill("Owner-E2E-Password-2026!")
                page.get_by_role("button", name="Entrar").click()
                page.locator("#context-panel").wait_for(state="visible")
                page.locator("#context-branch").select_option(label="01 · Matriz")
                page.locator("#context-pos").select_option(label="PDV-01 · Balcão 1")
                page.get_by_role("button", name="Entrar no PDV").click()
                try:
                    page.locator("#app-panel").wait_for(state="visible", timeout=35000)
                except Exception as error:
                    context_error = page.locator("#context-result").inner_text()
                    notice_error = page.locator("#notice").inner_text()
                    form_state = page.locator("#context-form").evaluate(
                        """form => ({
                            branch: form.querySelector('#context-branch')?.value,
                            branchOptions: [...form.querySelector('#context-branch').options].map(x => ({value:x.value,text:x.text})),
                            pos: form.querySelector('#context-pos')?.value,
                            posOptions: [...form.querySelector('#context-pos').options].map(x => ({value:x.value,text:x.text})),
                            posDisabled: form.querySelector('#context-pos')?.disabled,
                            submitDisabled: form.querySelector('button[type=submit]')?.disabled,
                            valid: form.checkValidity()
                        })"""
                    )
                    server.terminate()
                    try:
                        server.wait(timeout=5)
                    except subprocess.TimeoutExpired:
                        server.kill()
                        server.wait(timeout=5)
                    server_log.flush()
                    server_log.close()
                    server_output = server_log_path.read_text(encoding="utf-8", errors="replace")
                    raise AssertionError(
                        "Falha ao ativar contexto do OWNER. "
                        f"contexto={context_error!r}; aviso={notice_error!r}; "
                        f"formulario={form_state!r}; eventos_api={api_events!r}; "
                        f"erros_javascript={page_errors!r}; log_servidor={server_output[-12000:]!r}"
                    ) from error
                page.locator('nav button[data-tab="users"]').wait_for(state="visible")
                page.locator('nav button[data-tab="users"]').click()
                page.locator("#user-permission-target").select_option(label="operator-e2e · operator")
                page.locator('#permission-code option[value="purchase.receive.override"]').wait_for(state="attached")
                page.locator("#permission-code").select_option(label="purchase.receive.override")
                page.locator("#permission-reason").fill("Permissão temporária para apoio de compras")
                page.get_by_role("button", name="Conceder permissão").click()
                page.get_by_text("Permissão concedida. As sessões anteriores do funcionário foram invalidadas.").wait_for()
                # A concessão é persistida no backend e a lista efetiva é
                # recarregada pela interface. Esperar o conteúdo evita ler o DOM
                # antes da atualização assíncrona e preserva a validação funcional.
                try:
                    page.wait_for_function("""() => {
                      const node = document.querySelector("#permission-effective-list");
                      return node && node.textContent.includes("purchase.receive.override");
                    }""", timeout=10000)
                except Exception as error:
                    effective_dom = page.locator("#permission-effective-list").inner_text()
                    server_log.flush()
                    server_output = server_log_path.read_text(encoding="utf-8", errors="replace")
                    raise AssertionError(
                        "A permissão concedida não apareceu na lista efetiva. "
                        f"DOM={effective_dom!r}; eventos_api={api_events!r}; "
                        f"erros_javascript={page_errors!r}; log_servidor={server_output[-12000:]!r}"
                    ) from error
                effective_permissions = page.locator("#permission-effective-list").inner_text()
                assert "purchase.receive.override" in " ".join(effective_permissions.split()), (
                    "A permissão purchase.receive.override deveria constar na lista "
                    f"de permissões efetivas. Conteúdo observado: {effective_permissions!r}"
                )
                page.locator("#permission-reason").fill("Revogação após encerramento da tarefa")
                page.get_by_role("button", name="Revogar").click()
                page.get_by_text("Permissão revogada. As sessões anteriores do funcionário foram invalidadas.").wait_for()
                # Homologação da experiência de venda em tela Android.
                mobile_page = browser.new_page(viewport={"width": 390, "height": 844}, device_scale_factor=2, is_mobile=True, has_touch=True)
                mobile_errors = []
                mobile_page.on("pageerror", lambda error: mobile_errors.append(str(error)))
                mobile_page.goto(BASE_URL, wait_until="networkidle")
                mobile_page.get_by_label("Empresa / Código").fill("tiger")
                mobile_page.locator("#login-form input[name='username']").fill("admin")
                mobile_page.locator("#login-form input[name='password']").fill("E2E-Password-2026!")
                mobile_page.get_by_role("button", name="Entrar").click()
                mobile_page.locator("#context-panel").wait_for(state="visible")
                mobile_page.locator("#context-branch").select_option(label="01 · Matriz")
                mobile_page.locator("#context-pos").select_option(label="PDV-01 · Balcão 1")
                mobile_page.get_by_role("button", name="Entrar no PDV").click()
                mobile_page.locator("#tab-pos").wait_for(state="visible")
                assert mobile_page.locator(".pos-bottom-nav").is_visible()
                assert not mobile_page.locator('#app-panel>nav button[data-tab="products"]').is_visible()
                mobile_page.locator('.pos-bottom-nav button[data-pos-nav="menu"]').click()
                assert mobile_page.locator('#app-panel>nav button[data-tab="products"]').is_visible()
                mobile_page.locator('#app-panel>nav button[data-tab="pos"]').click()
                assert mobile_page.get_by_role("heading", name="Frente de Caixa").is_visible()
                assert not mobile_page.locator(".pos-cash-tools").evaluate("(node) => node.open")
                mobile_page.get_by_role("button", name="Abrir caixa para iniciar as vendas").wait_for(state="visible")
                mobile_page.get_by_role("button", name="Abrir caixa para iniciar as vendas").click()
                mobile_page.get_by_text("Caixa aberto. Inicie o atendimento.").wait_for()
                mobile_page.locator("#cash-open-primary").wait_for(state="hidden")
                mobile_page.locator("#pos-product-search").fill("Produto E2E")
                mobile_page.locator("#pos-add-form button").click()
                mobile_page.get_by_text("Produto adicionado ao carrinho.").wait_for()
                assert mobile_page.locator("#pos-product-search").evaluate("(node) => document.activeElement === node")
                assert "Produto E2E" in mobile_page.locator("#pos-cart").inner_text()
                # Concluir a venda no próprio viewport Android e validar a baixa de estoque.
                mobile_page.get_by_role("button", name="FINALIZAR VENDA").click()
                mobile_payment = mobile_page.locator("#pos-payment-rows .pos-payment-row").first
                mobile_payment.locator("[name=method]").select_option("PIX")
                mobile_payment.locator("[name=amount]").fill("20.00")
                mobile_page.get_by_role("button", name="Confirmar pagamento").click()
                mobile_page.get_by_text("Venda registrada e estoque atualizado.").wait_for()
                mobile_page.get_by_text("Venda #2 registrada. Total: R$ 20,00. Operador: admin.").wait_for()

                # O atalho de recibo deve imprimir a venda recém-registrada no viewport Android.
                with mobile_page.expect_popup() as receipt_popup_info:
                    mobile_page.locator(".pos-bottom-nav [data-pos-nav='receipt']").click()
                receipt_popup = receipt_popup_info.value
                receipt_popup.wait_for_load_state("load")
                receipt_text = receipt_popup.locator("body").inner_text()
                # Intl.NumberFormat pode inserir espaço inseparável entre R$ e o valor.
                normalized_receipt_text = receipt_text.replace("\u00a0", " ")
                assert "COMPROVANTE NÃO FISCAL" in normalized_receipt_text
                assert "Venda #2" in normalized_receipt_text
                assert "E2E-PROD-001 · Produto E2E" in normalized_receipt_text
                assert "Total: R$ 20,00" in normalized_receipt_text
                receipt_popup.close()

                # O atalho de recibo abre uma janela separada. Reativar o painel
                # POS pelo handler de navegação antes do cenário offline.
                mobile_page.locator('#app-panel>nav button[data-tab="pos"]').evaluate("(node) => node.click()")
                mobile_page.locator("#tab-pos").wait_for(state="visible")
                mobile_page.locator("#pos-product-search").wait_for(state="visible")

                # Venda offline: a falha real de transporte deve guardar o payload
                # no dispositivo e sincronizá-lo no mesmo caixa sem duplicidade.
                mobile_page.locator("#pos-product-search").fill("Produto E2E")
                mobile_page.locator("#pos-add-form button").click()
                mobile_page.get_by_text("Produto adicionado ao carrinho.").wait_for()
                mobile_page.get_by_role("button", name="FINALIZAR VENDA").click()
                offline_payment = mobile_page.locator("#pos-payment-rows .pos-payment-row").first
                offline_payment.locator("[name=method]").select_option("PIX")
                offline_payment.locator("[name=amount]").fill("20.00")
                mobile_page.route("**/api/sales", lambda route: route.abort())
                # Falha de armazenamento local: não limpar o carrinho nem perder a venda.
                mobile_page.evaluate("""() => {
                  window.__originalIndexedDbTransaction = IDBDatabase.prototype.transaction;
                  IDBDatabase.prototype.transaction = function(storeNames, mode, options) {
                    if (mode === "readwrite") throw new DOMException("Quota excedida", "QuotaExceededError");
                    return window.__originalIndexedDbTransaction.call(this, storeNames, mode, options);
                  };
                }""")
                mobile_page.get_by_role("button", name="Confirmar pagamento").click()
                mobile_page.get_by_text("Sem conexão e sem espaço para guardar a venda. Mantenha esta tela aberta e tente novamente.").wait_for()
                assert "Produto E2E" in mobile_page.locator("#pos-cart").inner_text(), (
                  "Falha ao persistir a fila não deve limpar o carrinho nem descartar a venda."
                )
                failed_queue_state = mobile_page.evaluate("""async () => {
                  const result = await window.AutogestaoOfflineStore.list();
                  return result.ok && result.items.length === 0;
                }""")
                assert failed_queue_state, "A falha simulada no IndexedDB não deve gravar uma fila parcial."
                mobile_page.evaluate("""() => {
                  IDBDatabase.prototype.transaction = window.__originalIndexedDbTransaction;
                  delete window.__originalIndexedDbTransaction;
                }""")
                mobile_page.get_by_role("button", name="Confirmar pagamento").click()
                mobile_page.get_by_text("Venda salva neste dispositivo. Aguardando sincronização.").wait_for()
                mobile_page.locator("#pos-offline-queue").wait_for(state="visible")
                assert "1 venda(s) aguardando sincronização" in mobile_page.locator("#pos-offline-count").inner_text()
                queued_payload = mobile_page.evaluate("""async () => {
                  const result = await window.AutogestaoOfflineStore.list();
                  const rows = result.items;
                  return result.ok && rows.length === 1 && rows[0].status === "pending"
                    && rows[0].payload.items.length === 1
                    && rows[0].payload.payments[0].amount === "20.00";
                }""")
                assert queued_payload, "A venda offline deve preservar payload, pagamento e status pendente."

                # Migração compatível da fila antiga: importa registros válidos,
                # não sobrescreve uma chave já gravada no IndexedDB e remove a
                # chave antiga somente após a transação ser confirmada.
                mobile_page.evaluate("""async () => {
                  const saved = await window.AutogestaoOfflineStore.list();
                  const context = JSON.parse(localStorage.getItem("autogestao_context") || "{}");
                  const legacy = {
                    idempotency_key: "legacy-migrated-test-001",
                    register_id: 1,
                    branch_id: context.branch_id,
                    pos_id: context.pos_id,
                    payload: {idempotency_key: "legacy-migrated-test-001", register_id: 1, items: [], payments: []},
                    total: 1,
                    created_at: new Date().toISOString(),
                    status: "pending",
                    error: null
                  };
                  const duplicate = {...saved.items[0], total: 999};
                  const duplicateLegacy = {...legacy, total: 777};
                  localStorage.setItem("autogestao_pos_offline_queue_v1", JSON.stringify([legacy, duplicateLegacy, duplicate]));
                }""")
                # A migração importa a nova linha e preserva o registro já gravado
                # no IndexedDB, mesmo quando a cópia antiga contém o mesmo ID.
                mobile_page.reload()
                mobile_page.locator("#pos-offline-queue").wait_for(state="visible")
                migration_state = mobile_page.evaluate("""async () => {
                  const result = await window.AutogestaoOfflineStore.list();
                  const original = result.items.find(item => item.idempotency_key !== "legacy-migrated-test-001");
                  return {
                    ok: result.ok,
                    count: result.items.length,
                    migrated: result.items.some(item => item.idempotency_key === "legacy-migrated-test-001"),
                    firstLegacyDuplicatePreserved: result.items.find(item => item.idempotency_key === "legacy-migrated-test-001")?.total === 1,
                    preserved: original && original.total === 20,
                    legacyRemoved: localStorage.getItem("autogestao_pos_offline_queue_v1") === null
                  };
                }""")
                assert migration_state["ok"] and migration_state["count"] == 2 and migration_state["migrated"] and migration_state["firstLegacyDuplicatePreserved"] and migration_state["preserved"] and migration_state["legacyRemoved"], (
                  f"A migração da fila antiga não foi concluída corretamente: {migration_state!r}"
                )
                mobile_page.evaluate("""async () => {
                  await window.AutogestaoOfflineStore.remove("legacy-migrated-test-001");
                }""")
                # Uma venda pendente deve impedir a troca de filial/PDV.
                original_context = mobile_page.evaluate("""() => ({
                  branch: localStorage.getItem("autogestao_context")
                    ? JSON.parse(localStorage.getItem("autogestao_context")).branch_id : null,
                  pos: localStorage.getItem("autogestao_context")
                    ? JSON.parse(localStorage.getItem("autogestao_context")).pos_id : null
                })""")
                mobile_page.get_by_role("button", name="Trocar filial / PDV").click()
                mobile_page.locator("#context-panel").wait_for(state="visible")
                mobile_page.locator("#context-pos").evaluate("""(select, posId) => {
                  const option = document.createElement("option");
                  option.value = String(Number(posId) + 999999);
                  option.textContent = "PDV alternativo de teste";
                  select.append(option);
                }""", original_context["pos"])
                mobile_page.locator("#context-pos").select_option(str(original_context["pos"] + 999999))
                mobile_page.get_by_role("button", name="Entrar no PDV").click()
                mobile_page.get_by_text(
                  "Há vendas pendentes vinculadas ao caixa original. A troca foi bloqueada para preservar os registros e permitir a sincronização no contexto correto."
                ).wait_for()
                assert mobile_page.evaluate(
                  "window.AutogestaoOfflineStore.list().then(result => result.items.length)"
                ) == 1, "A tentativa de troca não deve remover a venda pendente."
                mobile_page.locator("#context-pos").select_option(str(original_context["pos"]))
                mobile_page.get_by_role("button", name="Entrar no PDV").click()
                mobile_page.locator("#app-panel").wait_for(state="visible")
                assert mobile_page.evaluate(
                  "window.AutogestaoOfflineStore.list().then(result => result.items.length)"
                ) == 1, "Retornar ao contexto original deve preservar a fila offline."
                # Recarregar a sessão operacional garante que o caixa atual seja
                # consultado novamente antes de testar a nova tentativa da fila.
                mobile_page.reload()
                mobile_page.locator("#pos-offline-sync").wait_for(state="visible")
                mobile_page.wait_for_function("""async () => {
                  const result = await window.AutogestaoOfflineStore.list();
                  return result.ok && result.items.length === 1 && result.items[0].status === "pending";
                }""")
                assert not mobile_page.locator("#pos-offline-sync").is_disabled(), (
                  "A sincronização deve estar habilitada no contexto original após recarregar a sessão."
                )
                mobile_page.unroute("**/api/sales")

                # HTTP 503 é temporário: preservar a venda na fila para nova tentativa.
                mobile_page.route(
                    "**/api/sales",
                    lambda route: route.fulfill(
                        status=503,
                        content_type="application/json",
                        body='{"detail":"Serviço temporariamente indisponível."}',
                    ),
                )
                mobile_page.locator("#pos-offline-sync").click()
                mobile_page.get_by_text(
                    "Falha temporária. A venda permanece pendente para nova tentativa."
                ).wait_for()
                retry_state = mobile_page.evaluate("""async () => {
                  const result = await window.AutogestaoOfflineStore.list();
                  const rows = result.items;
                  return result.ok && rows.length === 1 && rows[0].status === "pending"
                    && rows[0].error.includes("HTTP 503");
                }""")
                assert retry_state, "HTTP 503 deve manter a venda pendente e preservar seu registro."

                mobile_page.unroute("**/api/sales")
                mobile_page.locator("#pos-offline-sync").click()
                mobile_page.get_by_text("Venda #3 sincronizada. Total: R$ 20,00.").wait_for()
                mobile_page.locator("#pos-offline-queue").wait_for(state="hidden")
                assert mobile_page.evaluate(
                    "window.AutogestaoOfflineStore.list().then(result => result.ok && result.items.length === 0)"
                ), "A fila deve remover a venda após sincronização confirmada."

                stock_after_sync = mobile_page.evaluate("""async () => {
                  const token = localStorage.getItem("autogestao_token");
                  const headers = {Authorization: "Bearer " + token};
                  const productsResponse = await fetch("/api/products", {headers});
                  if (!productsResponse.ok) throw new Error("Falha ao consultar produtos após sincronização.");
                  const products = await productsResponse.json();
                  const product = products.find(item => item.sku === "E2E-PROD-001");
                  if (!product) throw new Error("Produto E2E não localizado após sincronização.");
                  const stockResponse = await fetch("/api/products/" + product.id + "/stock", {headers});
                  if (!stockResponse.ok) throw new Error("Falha ao consultar saldo após sincronização.");
                  return await stockResponse.json();
                }""")
                assert str(stock_after_sync["quantity"]) == "9.000", (
                    "A venda sincronizada deve baixar uma unidade no estoque. "
                    f"Saldo retornado: {stock_after_sync!r}"
                )

                # Dados locais ilegíveis devem ser preservados, bloquear sincronização
                # e impedir a troca de filial/PDV.
                mobile_page.evaluate("""() => {
                  localStorage.setItem("autogestao_pos_offline_queue_v1", "{registro-corrompido");
                  window.dispatchEvent(new Event("online"));
                }""")
                mobile_page.locator("#pos-offline-queue").wait_for(state="visible")
                assert "fila de vendas ilegível" in mobile_page.locator("#pos-offline-count").inner_text().lower()
                assert mobile_page.locator("#pos-offline-sync").is_disabled()
                mobile_page.get_by_role("button", name="Trocar filial / PDV").click()
                mobile_page.locator("#context-panel").wait_for(state="visible")
                mobile_page.locator("#context-pos").evaluate("""(select) => {
                  const option = document.createElement("option");
                  option.value = String(Number(select.value) + 999999);
                  option.textContent = "PDV alternativo de teste";
                  select.append(option);
                }""")
                corrupt_target = mobile_page.locator("#context-pos").locator("option").last.get_attribute("value")
                mobile_page.locator("#context-pos").select_option(corrupt_target)
                mobile_page.get_by_role("button", name="Entrar no PDV").click()
                mobile_page.get_by_text(
                  "O registro local de vendas não pode ser lido. Não troque de filial ou PDV neste dispositivo até a análise dos dados."
                ).wait_for()
                assert mobile_page.evaluate(
                  "localStorage.getItem('autogestao_pos_offline_queue_v1')"
                ) == "{registro-corrompido", "A fila ilegível deve permanecer preservada."
                assert not mobile_errors, f"Erros JavaScript no PDV Android: {mobile_errors!r}"
                mobile_page.close()
                browser.close()
        finally:
            if server.poll() is None:
                server.terminate()
                try:
                    server.wait(timeout=5)
                except subprocess.TimeoutExpired:
                    server.kill()
                    server.wait(timeout=5)
            if not server_log.closed:
                server_log.close()

if __name__ == "__main__":
    main()