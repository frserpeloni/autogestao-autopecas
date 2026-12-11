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
    register_id = 41
    branch_id = 1
    pos_id = 2
    post_statuses = []

    def log_message(self, *_args):
        pass

    def do_GET(self):
        if self.path == "/__test_state":
            body = json.dumps({"post_count": len(self.__class__.posts), "completed_count": self.__class__.completed_posts, "idempotency_keys": [item.get("idempotency_key") for item in self.__class__.posts]}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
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
        self.__class__.posts.append(payload)
        status = self.__class__.post_statuses.pop(0) if self.__class__.post_statuses else 201
        body = b'{"id":91,"status":"PENDING_IDENTIFICATION"}'
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)
        self.__class__.completed_posts += 1


def main():
    Handler.posts = []
    Handler.post_statuses = []
    Handler.completed_posts = 0
    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    url = f"http://127.0.0.1:{server.server_port}/"
    try:
        with sync_playwright() as playwright:
            browser = playwright.chromium.launch()
            context = browser.new_context()
            page = context.new_page()
            page.goto(url)
            # Keep this retry case deterministic: suppress the automatic sync
            # listener only, while retaining the online UI refresh listener.
            page.evaluate("""() => {
              const originalAdd = window.addEventListener.bind(window);
              let onlineListeners = 0;
              window.addEventListener = (type, listener, options) => {
                if (type === "online" && onlineListeners++ === 0) {
                  window.__testAutoSyncListener = listener;
                  return;
                }
                return originalAdd(type, listener, options);
              };
            }""")
            page.add_script_tag(content=SCRIPT)
            page.evaluate("document.dispatchEvent(new Event(\u0027DOMContentLoaded\u0027))")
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
            # Playwright's offline toggle emits the browser online event itself.
            # Dispatching another event would start a second concurrent sync and
            # consume the queued 201 response before the manual retry assertion.
            context.set_offline(False)
            page.wait_for_function("""() => navigator.onLine === true""")
            page.wait_for_function("""async () => {
              const result = await window.SermaxDiversosOfflineStore.list();
              const button = document.querySelector("#diversos-offline-sync");
              return result.ok && result.items.length === 1 && result.items[0].status === "pending"
                && button && !button.disabled;
            }""")
            # First explicit attempt receives 503 and must retain the entry.
            page.locator("#diversos-offline-sync").click()
            page.wait_for_function("""async () => (await (await fetch("/__test_state")).json()).post_count === 1""")
            page.wait_for_function("""async () => {
              const state = await (await fetch("/__test_state")).json();
              const result = await window.SermaxDiversosOfflineStore.list();
              const button = document.querySelector("#diversos-offline-sync");
              return state.completed_count === 1 && result.ok && result.items.length === 1
                && result.items[0].status === "pending" && button && !button.disabled;
            }""")
            # Second explicit attempt succeeds with the same idempotency key.
            page.locator("#diversos-offline-sync").click()
            page.wait_for_function("""async () => {
              const result = await window.SermaxDiversosOfflineStore.list();
              return result.ok && result.items.length === 0;
            }""")
            posted = page.evaluate("""async () => (await (await fetch("/__test_state")).json()).idempotency_keys""")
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
