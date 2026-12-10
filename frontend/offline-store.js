(function () {
  "use strict";

  const LEGACY_KEY = "autogestao_pos_offline_queue_v1";
  const DB_NAME = "sermax_autogestao";
  const DB_VERSION = 1;
  const STORE_NAME = "offline_sales";
  let databasePromise = null;

  function requestResult(request) {
    return new Promise((resolve, reject) => {
      request.onsuccess = () => resolve(request.result);
      request.onerror = () => reject(request.error || new Error("Falha ao acessar o armazenamento local."));
    });
  }

  function transactionResult(transaction) {
    return new Promise((resolve, reject) => {
      transaction.oncomplete = () => resolve(true);
      transaction.onabort = () => reject(transaction.error || new Error("A gravação local foi cancelada."));
      transaction.onerror = () => reject(transaction.error || new Error("Falha na gravação local."));
    });
  }

  function openDatabase() {
    if (!("indexedDB" in window)) {
      return Promise.reject(new Error("Este navegador não oferece IndexedDB. A fila offline foi bloqueada para preservar os dados."));
    }
    if (!databasePromise) {
      const pending = new Promise((resolve, reject) => {
        const request = indexedDB.open(DB_NAME, DB_VERSION);
        request.onupgradeneeded = () => {
          const database = request.result;
          if (!database.objectStoreNames.contains(STORE_NAME)) {
            database.createObjectStore(STORE_NAME, { keyPath: "idempotency_key" });
          }
        };
        request.onsuccess = () => {
          const database = request.result;
          // Uma abertura bloqueada pode disparar onsuccess tardiamente.
          // Se a promessa já foi invalidada, fecha a conexão órfã e não a publica.
          if (databasePromise !== pending) {
            database.close();
            return;
          }
          database.onversionchange = () => {
            database.close();
            if (databasePromise === pending) databasePromise = null;
          };
          resolve(database);
        };
        request.onerror = () => {
          if (databasePromise === pending) databasePromise = null;
          reject(request.error || new Error("Não foi possível abrir o banco local de contingência."));
        };
        request.onblocked = () => {
          if (databasePromise === pending) databasePromise = null;
          reject(new Error("A atualização do armazenamento local está bloqueada por outra aba. Feche as outras abas do SERMAX AUTOGESTÃO."));
        };
      });
      databasePromise = pending;
    }
    return databasePromise;
  }

  function validateLegacyQueue(raw) {
    let rows;
    try {
      rows = JSON.parse(raw);
    } catch {
      throw new Error("A fila antiga de vendas está ilegível. Os dados originais foram preservados.");
    }
    if (!Array.isArray(rows) || rows.some(row =>
      !row || typeof row !== "object" || Array.isArray(row) ||
      typeof row.idempotency_key !== "string" || !row.idempotency_key
    )) {
      throw new Error("A fila antiga de vendas tem estrutura inválida. Os dados originais foram preservados.");
    }
    return rows;
  }

  async function migrateLegacy(database) {
    let raw;
    try {
      raw = localStorage.getItem(LEGACY_KEY);
    } catch {
      throw new Error("Não foi possível ler a fila antiga. A troca de PDV e a sincronização foram bloqueadas.");
    }
    if (raw === null || raw === "") return;

    const rows = validateLegacyQueue(raw);
    if (!rows.length) {
      localStorage.removeItem(LEGACY_KEY);
      return;
    }

    const transaction = database.transaction(STORE_NAME, "readwrite");
    const completed = transactionResult(transaction);
    const store = transaction.objectStore(STORE_NAME);
    const keysRequest = store.getAllKeys();
    keysRequest.onsuccess = () => {
      try {
        const existingKeys = new Set(keysRequest.result);
        for (const row of rows) {
          if (existingKeys.has(row.idempotency_key)) continue;
          store.add(row);
          existingKeys.add(row.idempotency_key);
        }
      } catch {
        transaction.abort();
      }
    };
    await completed;
    localStorage.removeItem(LEGACY_KEY);
  }

  async function ready() {
    try {
      const database = await openDatabase();
      await migrateLegacy(database);
      return { ok: true, database, error: null };
    } catch (error) {
      return { ok: false, database: null, error: error.message || "Falha no armazenamento local." };
    }
  }

  async function list() {
    const status = await ready();
    if (!status.ok) return { ok: false, items: [], error: status.error };
    try {
      const transaction = status.database.transaction(STORE_NAME, "readonly");
      const rows = await requestResult(transaction.objectStore(STORE_NAME).getAll());
      return { ok: true, items: rows.sort((a, b) => String(a.created_at).localeCompare(String(b.created_at))), error: null };
    } catch (error) {
      return { ok: false, items: [], error: error.message || "Falha ao consultar as vendas pendentes." };
    }
  }

  async function add(item) {
    const status = await ready();
    if (!status.ok) return false;
    try {
      const transaction = status.database.transaction(STORE_NAME, "readwrite");
      const completed = transactionResult(transaction);
      const store = transaction.objectStore(STORE_NAME);
      const existingRequest = store.get(item.idempotency_key);
      existingRequest.onsuccess = () => {
        if (!existingRequest.result) store.add(item);
      };
      await completed;
      return true;
    } catch {
      return false;
    }
  }

  async function update(item) {
    const status = await ready();
    if (!status.ok) return false;
    try {
      const transaction = status.database.transaction(STORE_NAME, "readwrite");
      const completed = transactionResult(transaction);
      transaction.objectStore(STORE_NAME).put(item);
      await completed;
      return true;
    } catch {
      return false;
    }
  }

  async function remove(idempotencyKey) {
    const status = await ready();
    if (!status.ok) return false;
    try {
      const transaction = status.database.transaction(STORE_NAME, "readwrite");
      const completed = transactionResult(transaction);
      transaction.objectStore(STORE_NAME).delete(idempotencyKey);
      await completed;
      return true;
    } catch {
      return false;
    }
  }

  window.AutogestaoOfflineStore = { list, add, update, remove };
})();
