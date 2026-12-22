(function () {
  "use strict";
  const DB_NAME = "sermax_diversos_offline";
  const STORE = "pending_manual_sales";
  const CONTEXT_KEY = "autogestao_context";
  const REGISTER_KEY = "sermax_diversos_register_context";
  const nativeFetch = window.fetch.bind(window);

  function openDb() {
    return new Promise((resolve, reject) => {
      const request = indexedDB.open(DB_NAME, 1);
      request.onupgradeneeded = () => {
        if (!request.result.objectStoreNames.contains(STORE)) request.result.createObjectStore(STORE, { keyPath: "idempotency_key" });
      };
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error || new Error("Falha no banco offline DIVERSOS."));
      request.onblocked = () => reject(new Error("Banco offline DIVERSOS bloqueado por outra aba."));
    });
  }

  async function transact(mode, operation) {
    const db = await openDb();
    try {
      return await new Promise((resolve, reject) => {
        const tx = db.transaction(STORE, mode), store = tx.objectStore(STORE);
        let value;
        operation(store, result => { value = result; });
        tx.oncomplete = () => resolve(value);
        tx.onerror = () => reject(tx.error || new Error("Falha ao gravar fila DIVERSOS."));
        tx.onabort = () => reject(tx.error || new Error("Gravação DIVERSOS cancelada."));
      });
    } finally { db.close(); }
  }
  const list = () => transact("readonly", (store, set) => {
    const request = store.getAll(); request.onsuccess = () => set(request.result || []);
  });
  const add = item => transact("readwrite", (store, set) => {
    const request = store.get(item.idempotency_key);
    request.onsuccess = () => {
      const existing = request.result;
      if (existing) {
        const sameRequest = String(existing.amount) === String(item.amount)
          && Number(existing.register_id) === Number(item.register_id)
          && Number(existing.branch_id) === Number(item.branch_id)
          && Number(existing.pos_id) === Number(item.pos_id);
        set(sameRequest ? existing : null);
        return;
      }
      const write = store.add(item);
      write.onsuccess = () => set(item);
    };
  });
  const update = item => transact("readwrite", (store, set) => { store.put(item); set(true); });
  const remove = key => transact("readwrite", (store, set) => { store.delete(key); set(true); });

  window.SermaxDiversosOfflineStore = {
    async list() {
      try { return { ok: true, items: await list() }; }
      catch (error) { return { ok: false, items: [], error: String(error?.message || error) }; }
    }
  };

  function context() {
    try {
      const value = JSON.parse(localStorage.getItem(CONTEXT_KEY) || "{}");
      return { branch_id: Number(value.branch_id), pos_id: Number(value.pos_id) };
    } catch { return { branch_id: 0, pos_id: 0 }; }
  }
  function authHeaders() {
    const token = localStorage.getItem("autogestao_token") || window.__autogestaoStartupToken || "";
    return { "Content-Type": "application/json", ...(token ? { Authorization: "Bearer " + token } : {}) };
  }
  async function queue(payload) {
    const current = context();
    const savedContext = JSON.parse(localStorage.getItem(REGISTER_KEY) || "{}");
    if (!savedContext.register_id || savedContext.branch_id !== current.branch_id || savedContext.pos_id !== current.pos_id) {
      throw new TypeError("Sem conexão e sem confirmação do caixa original. O lançamento não foi aceito. Mantenha o caixa e tente novamente quando houver conexão.");
    }
    const item = {
      idempotency_key: String(payload.idempotency_key || ""), amount: String(payload.amount || ""),
      register_id: Number(savedContext.register_id), branch_id: current.branch_id, pos_id: current.pos_id,
      created_at: new Date().toISOString(), status: "pending", error: null
    };
    let storedItem = null;
    try {
      storedItem = item.idempotency_key && item.amount ? await add(item) : null;
    } catch (error) {
      // A falha de persistência local nunca equivale a uma venda aceita.
      // Padroniza o erro como falha de transporte para que a camada chamadora
      // mantenha a operação pendente e não apresente confirmação ao operador.
      throw new TypeError(
        "Falha ao gravar o lançamento no armazenamento local. O lançamento não foi aceito. Preserve esta tela e tente novamente.",
        { cause: error }
      );
    }
    if (!storedItem) {
      throw new TypeError("A chave do lançamento já existe com dados diferentes ou não foi possível confirmar a gravação local. O lançamento não foi aceito.");
    }
    render();
    return new Response(JSON.stringify({
      id: "OFFLINE-" + storedItem.idempotency_key, amount: storedItem.amount, status: "PENDING_SYNC",
      register_id: storedItem.register_id, created_at: storedItem.created_at
    }), { status: 201, headers: { "Content-Type": "application/json" } });
  }

  let syncInFlight = false;

  async function performSync() {
    if (!navigator.onLine) return;
    let items;
    try { items = await list(); } catch { return; }
    for (const item of items) {
      if (item.status === "blocked") continue;
      const current = context();
      if (current.branch_id !== item.branch_id || current.pos_id !== item.pos_id) {
        item.status = "blocked"; item.error = "Filial ou PDV diferente do lançamento original.";
        await update(item); continue;
      }
      try {
        const registerResponse = await nativeFetch("/api/cash-registers/current", { headers: authHeaders() });
        if (!registerResponse.ok) break;
        const register = await registerResponse.json();
        if (register.status !== "OPEN" || Number(register.id) !== item.register_id ||
            Number(register.branch_id) !== item.branch_id || Number(register.pos_id) !== item.pos_id) {
          item.status = "blocked";
          item.error = "O caixa original não está aberto. O lançamento foi preservado sem associação a outro caixa.";
          await update(item); continue;
        }
        const response = await nativeFetch("/api/manual-sales", {
          method: "POST", headers: authHeaders(),
          body: JSON.stringify({ idempotency_key: item.idempotency_key, amount: item.amount })
        });
        if (response.ok) {
          await remove(item.idempotency_key);
          window.dispatchEvent(new CustomEvent("sermax-diversos-synced", { detail: { amount: item.amount } }));
          continue;
        }
        if (response.status >= 500 || [408, 425, 429].includes(response.status)) break;
        item.status = "blocked";
        const data = await response.json().catch(() => ({}));
        item.error = typeof data.detail === "string" ? data.detail : "Servidor recusou a sincronização (HTTP " + response.status + ").";
        await update(item);
      } catch { break; }
    }
  }

  async function sync() {
    if (!navigator.onLine || syncInFlight) return;
    syncInFlight = true;
    try {
      await performSync();
    } finally {
      // Duplicate online events must not trigger a second request automatically.
      // Keep manual retry available after the current attempt has settled.
      syncInFlight = false;
      await render();
    }
  }

  async function render() {
    const panel = document.querySelector("#diversos-offline-queue");
    const listNode = document.querySelector("#diversos-offline-list");
    if (!panel || !listNode) return;
    try {
      const items = await list();
      panel.classList.toggle("hidden", items.length === 0);
      listNode.innerHTML = items.map(item =>
        "<li>" + new Date(item.created_at).toLocaleString("pt-BR") + " · " +
        Number(item.amount).toLocaleString("pt-BR", { style: "currency", currency: "BRL" }) + " · " +
        (item.status === "blocked" ? String(item.error || "Revisão necessária") : "Aguardando sincronização") + "</li>"
      ).join("");
      const button = document.querySelector("#diversos-offline-sync");
      if (button) button.disabled = !navigator.onLine || items.length === 0 || syncInFlight;
    } catch {
      panel.classList.remove("hidden");
      listNode.textContent = "Falha no armazenamento local. Preserve este dispositivo e não limpe os dados do navegador.";
    }
  }

  window.fetch = async function (input, init) {
    const url = typeof input === "string" ? input : input.url;
    const method = String(init?.method || (typeof input === "object" && input.method) || "GET").toUpperCase();
    if (url.includes("/api/cash-registers/current") && method === "GET") {
      const response = await nativeFetch(input, init);
      if (response.ok) {
        const register = await response.clone().json().catch(() => null);
        if (register && register.status === "OPEN" && Number(register.id) > 0) {
          localStorage.setItem(REGISTER_KEY, JSON.stringify({
            register_id: Number(register.id), branch_id: Number(register.branch_id), pos_id: Number(register.pos_id)
          }));
        }
      }
      return response;
    }
    if (url.includes("/api/manual-sales") && method === "POST") {
      const payload = JSON.parse(init?.body || "{}");
      if (!navigator.onLine) return queue(payload);
      try { return await nativeFetch(input, init); }
      catch (error) {
        if (error instanceof TypeError) return queue(payload);
        throw error;
      }
    }
    return nativeFetch(input, init);
  };

  function initializeOfflineQueueUI() {
    document.querySelector("#diversos-offline-sync")?.addEventListener("click", sync);
    render();
  }
  // Also initialize when this script is injected after DOMContentLoaded.
  if (document.readyState === "loading") {
    document.addEventListener("DOMContentLoaded", initializeOfflineQueueUI, { once: true });
  } else {
    initializeOfflineQueueUI();
  }
  window.addEventListener("online", sync);
  window.addEventListener("online", render);
  window.addEventListener("offline", render);
  window.addEventListener("sermax-diversos-synced", () => {
    const result = document.querySelector("#diversos-entry-result");
    if (result) result.textContent = "Lançamento DIVERSOS sincronizado. A identificação dos produtos continua pendente.";
  });
  render();
})();
