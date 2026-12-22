"""Focused browser regression tests for the DIVERSOS offline queue."""
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from playwright.sync_api import sync_playwright

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = (ROOT / "frontend" / "diversos-offline.js").read_text(encoding="utf-8")


class Handler(BaseHTTPRequestHandler):
    posts = []
    post_results = []
    register_id = 41
    branch_id = 1
    pos_id = 2
    post_statuses = []
    state_lock = threading.Lock()

    def log_message(self, *_args):
        pass

    def do_GET(self):
        if self.path.split("?", 1)[0] == "/__test_state":
            with self.__class__.state_lock:
                snapshot = {
                    "post_count": len(self.__class__.posts),
                    "success_count": sum(200 <= item["status"] < 300 for item in self.__class__.post_results),
                    "attempts": list(self.__class__.post_results),
                    "idempotency_keys": [item.get("idempotency_key") for item in self.__class__.posts],
                }
            body = json.dumps(snapshot).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
            self.send_header("Pragma", "no-cache")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/":
            body = b"<!doctype html><html><body><section id='diversos-offline-queue' class='hidden'><ul id='diversos-offline-list'></ul><button id='diversos-offline-sync'></button></section><p id='diversos-entry-result'></p></body></html>"
            self.send_response(200)
            self.send_header("Content-Type", "text/html; charset=utf-8")
            self.end_headers()
            self.wfile.write(body)
            return
        if self.path == "/api/cash-registers/current":
            body = json.dumps({
                "id": self.register_id, "status": "OPEN",
                "branch_id": self.branch_id, "pos_id": self.pos_id
            }).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_error(404)

    def do_POST(self):
        if self.path != "/api/manual-sales":
            self.send_error(404)
            return
        payload = json.loads(self.rfile.read(int(self.headers.get("Content-Length", "0"))))
        with self.__class__.state_lock:
            status = self.__class__.post_statuses.pop(0) if self.__class__.post_statuses else 201
            sequence = len(self.__class__.posts) + 1
            # Publica request e resultado juntos. O endpoint de diagnóstico
            # nunca observa contagens divergentes entre tentativas e chaves.
            self.__class__.posts.append(payload)
            self.__class__.post_results.append({
                "sequence": sequence,
                "status": status,
                "idempotency_key": payload.get("idempotency_key"),
            })
        body = b'{"id":91,"status":"PENDING_IDENTIFICATION"}'
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)


def main():
    Handler.posts = []
    Handler.post_results = []
    Handler.post_statuses = []
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}/"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context()
            page = context.new_page()
            page_errors = []
            page.on("pageerror", lambda error: page_errors.append(str(error)))
            page.goto(url)
            page.add_script_tag(content=SCRIPT)
            page.evaluate("""() => {
              localStorage.setItem("autogestao_context", JSON.stringify({branch_id:1,pos_id:2}));
              localStorage.setItem("sermax_diversos_register_context", JSON.stringify({
                register_id:41,branch_id:1,pos_id:2
              }));
            }""")

            # Offline write and same-key retry must preserve one identical record.
            context.set_offline(True)
            for _ in range(2):
                page.evaluate("""async () => {
                  const response = await fetch("/api/manual-sales", {
                    method:"POST", headers:{"Content-Type":"application/json"},
                    body:JSON.stringify({idempotency_key:"diversos-e2e-001",amount:"25.00"})
                  });
                  if (response.status !== 201) throw new Error("Offline request was not accepted locally.");
                }""")
            state = page.evaluate("""async () => {
              const result = await window.SermaxDiversosOfflineStore.list();
              return {ok:result.ok,count:result.items.length,item:result.items[0]};
            }""")
            assert state["ok"] and state["count"] == 1, f"Duplicate retry created multiple entries: {state!r}"
            assert state["item"]["register_id"] == 41 and state["item"]["amount"] == "25.00"

            # Reconnect sync: a temporary server response retains the queue;
            # the next attempt uses the same idempotency key and removes it only on success.
            Handler.post_statuses = [503, 201]
            # Reconnection triggers the automatic sync. The first server
            # response is a temporary 503, so the queue must remain pending.
            context.set_offline(False)
            page.wait_for_function("""() => navigator.onLine === true""")
            # Prove that the automatic sync entered its in-flight state before
            # waiting for its 503 response. The initial button is enabled by
            # default, so checking only "enabled" can race the first sync.
            page.wait_for_function("""() => {
              const button = document.querySelector("#diversos-offline-sync");
              return button && button.disabled;
            }""")
            page.wait_for_function("""async () => {
              const state = await (await fetch("/__test_state?check=" + Date.now(), {cache:"no-store"})).json();
              const result = await window.SermaxDiversosOfflineStore.list();
              const button = document.querySelector("#diversos-offline-sync");
              return state.attempts.length === 1 && state.attempts[0].status === 503
                && state.success_count === 0 && result.ok && result.items.length === 1
                && result.items[0].status === "pending" && button && !button.disabled;
            }""")
            # Manual retry receives 201 and must reuse the same idempotency key.
            # Capture browser-side errors and prove that the click handler executes.
            button = page.locator("#diversos-offline-sync")
            assert button.is_enabled(), "Manual retry button remained disabled after the 503 response."
            button.click()
            page.wait_for_function("""async () => {
              const state = await (await fetch("/__test_state?check=" + Date.now(), {cache:"no-store"})).json();
              const result = await window.SermaxDiversosOfflineStore.list();
              const complete = state.post_count === 2 && state.success_count === 1
                && state.attempts.length === 2 && state.attempts[0].status === 503
                && state.attempts[1].status === 201
                && state.idempotency_keys.length === 2
                && state.idempotency_keys[0] === "diversos-e2e-001"
                && state.idempotency_keys[1] === "diversos-e2e-001"
                && result.ok && result.items.length === 0;
              return complete;
            }""", timeout=5000)
            posted = page.evaluate("""async () => {
              const state = await (await fetch("/__test_state?verify=" + Date.now(), {cache:"no-store"})).json();
              return state.idempotency_keys;
            }""")
            assert not page_errors, f"Browser error during manual retry: {page_errors!r}"
            assert posted == ["diversos-e2e-001", "diversos-e2e-001"], f"Retry changed idempotency key: {posted!r}"

            # A different branch/PDV must block and preserve the original entry.
            context.set_offline(True)
            page.evaluate("""async () => {
              const response = await fetch("/api/manual-sales", {
                method:"POST", headers:{"Content-Type":"application/json"},
                body:JSON.stringify({idempotency_key:"diversos-e2e-002",amount:"13.50"})
              });
              if (response.status !== 201) throw new Error("Second offline entry failed.");
              localStorage.setItem("autogestao_context", JSON.stringify({branch_id:9,pos_id:8}));
            }""")
            context.set_offline(False)
            page.evaluate("window.dispatchEvent(new Event('online'))")
            page.wait_for_function("""async () => {
              const result = await window.SermaxDiversosOfflineStore.list();
              return result.ok && result.items.length === 1 && result.items[0].status === "blocked";
            }""")
            blocked = page.evaluate("""async () => {
              const result = await window.SermaxDiversosOfflineStore.list();
              return result.items[0];
            }""")
            assert blocked["register_id"] == 41 and blocked["branch_id"] == 1 and blocked["pos_id"] == 2
            assert len(Handler.posts) == 2, "Mismatched context must not send the entry to another register."

            # Storage failure must reject local acceptance and leave no false record.
            page.evaluate("""() => {
              localStorage.setItem("autogestao_context", JSON.stringify({branch_id:1,pos_id:2}));
              window.__originalTransaction = IDBDatabase.prototype.transaction;
              IDBDatabase.prototype.transaction = function(names, mode, options) {
                if (mode === "readwrite") throw new DOMException("Quota exceeded","QuotaExceededError");
                return window.__originalTransaction.call(this,names,mode,options);
              };
            }""")
            context.set_offline(True)
            rejected = page.evaluate("""async () => {
              try {
                await fetch("/api/manual-sales", {
                  method:"POST", headers:{"Content-Type":"application/json"},
                  body:JSON.stringify({idempotency_key:"diversos-e2e-003",amount:"8.00"})
                });
                return false;
              } catch (error) {
                return error instanceof TypeError;
              }
            }""")
            assert rejected, "IndexedDB write failure must not return a successful offline sale."
            page.evaluate("""() => {
              IDBDatabase.prototype.transaction = window.__originalTransaction;
              delete window.__originalTransaction;
            }""")
            preserved = page.evaluate("""async () => {
              const result = await window.SermaxDiversosOfflineStore.list();
              return result.ok && result.items.length === 1
                && result.items[0].idempotency_key === "diversos-e2e-002";
            }""")
            assert preserved, "Storage failure must preserve the existing blocked entry."
            browser.close()
    finally:
        server.shutdown()
        server.server_close()
        thread.join(timeout=3)


if __name__ == "__main__":
    main()
