(() => {
  const originalRefresh = refresh;
  const originalApi = api;
  const decodePayload = token => {
    try {
      const part = token.split(".")[0].replace(/-/g, "+").replace(/_/g, "/");
      return JSON.parse(atob(part + "=".repeat((4 - part.length % 4) % 4)));
    } catch {
      return null;
    }
  };
  function readSavedContext() {
    try {
      const value = JSON.parse(localStorage.getItem("autogestao_context") || "{}");
      return value && typeof value === "object" && !Array.isArray(value) ? value : {};
    } catch {
      return {};
    }
  }

  const contextPanel = document.createElement("section");
  contextPanel.id = "context-panel";
  contextPanel.className = "panel login hidden";
  contextPanel.innerHTML = '<h2>Selecionar local de operação</h2><p class="hint">Escolha a filial e o PDV autorizados para esta sessão.</p><form id="context-form"><label>Filial<select id="context-branch" required></select></label><label>PDV<select id="context-pos" required></select></label><button type="submit">Entrar no PDV</button></form><p id="context-result" class="result"></p>';
  document.querySelector("#login-panel").after(contextPanel);

  const contextLabel = document.createElement("p");
  contextLabel.id = "active-context";
  contextLabel.className = "hint";
  document.querySelector("#app-panel").prepend(contextLabel);

  const switchContextButton = document.createElement("button");
  switchContextButton.type = "button";
  switchContextButton.className = "secondary";
  switchContextButton.textContent = "Trocar filial / PDV";
  switchContextButton.addEventListener("click", () => {
    loadContexts().catch(error => notice(error.message, true));
  });
  contextLabel.after(switchContextButton);

  let availableContexts = [];
  let renewing = false;

  async function applyPermissionVisibility() {
    const response = await fetch("/api/auth/permissions", {
      headers: { Authorization: "Bearer " + state.token }
    });
    if (!response.ok) throw new Error("Não foi possível carregar as permissões da sessão.");
    const data = await response.json();
    const permissions = data.permissions || [];
    const tokenPayload = decodePayload(state.token) || {};
    window.__autogestaoRole = tokenPayload.role || tokenPayload.user_role || "";
    window.__autogestaoPermissions = permissions;
    const has = code => permissions.includes(code);
    const tabPermissions = {
      products: "product.read",
      stock: "inventory.read",
      suppliers: "supplier.manage",
      purchases: "purchase.read",
      pos: "sale.create",
      sales: "sale.read",
      discounts: "discount.limit.manage",
      payables: "payable.read",
      users: "user.manage"
    };
    document.querySelectorAll("nav button[data-tab]").forEach(button => {
      const permission = tabPermissions[button.dataset.tab];
      button.classList.toggle("hidden", permission ? (button.dataset.tab === "users" ? window.__autogestaoRole !== "owner" : !has(permission)) : false);
    });

    const visibility = [
      ["#product-form", "product.create"],
      ["#stock-form", "inventory.adjust"],
      ["#supplier-form", "supplier.manage"],
      ["#purchase-form", "purchase.create"],
      ["#purchase-receive-panel", "purchase.receive"],
      ["#discount-limit-form", "discount.limit.manage"],
      ["#payable-form", "payable.create"],
      ["#permission-grant-form", "user.manage"],
      ["#pos-add-form", "sale.create"],
      ["#cash-open", "cash.open"],
      ["#cash-movement-form", "cash.movement.create"]
    ];
    for (const [selector, permission] of visibility) {
      const element = document.querySelector(selector);
      if (element) element.classList.toggle("hidden", !has(permission));
    }
    const closeButton = document.querySelector("#cash-close");
    if (closeButton) closeButton.classList.toggle("hidden", !has("cash.close.own") && !has("cash.close.others"));
    const reason = document.querySelector("#cash-close-reason");
    if (reason?.parentElement) reason.parentElement.classList.toggle("hidden", !has("cash.close.others"));
    const cashStatus = document.querySelector("#cash-status");
    if (cashStatus) cashStatus.classList.toggle("hidden", !has("cash.read.own_pos"));
    for (const selector of ["#sales-report-summary", "#sales-report-payments", "#sales-report-operators"]) {
      const element = document.querySelector(selector);
      if (element) element.classList.toggle("hidden", !has("report.branch.read"));
    }
    const active = document.querySelector("nav button.active");
    if (active?.classList.contains("hidden")) {
      document.querySelector("nav button:not(.hidden)")?.click();
    }
  }

  async function revokeToken(token) {
    if (!token) return true;
    try {
      const response = await fetch("/api/auth/logout", {
        method: "POST",
        headers: { Authorization: "Bearer " + token }
      });
      return response.ok;
    } catch {
      return false;
    }
  }

  function showContextPanel(show) {
    contextPanel.classList.toggle("hidden", !show);
    document.querySelector("#login-panel").classList.add("hidden");
    document.querySelector("#app-panel").classList.toggle("hidden", show);
    document.querySelector("#logout").classList.toggle("hidden", false);
  }

  function renderPosOptions() {
    const branchId = Number(document.querySelector("#context-branch").value);
    const branch = availableContexts.find(item => item.branch.id === branchId);
    const points = branch ? (branch.points_of_sale || []) : [];
    document.querySelector("#context-pos").innerHTML = points.map(point =>
      '<option value="' + point.id + '">' + esc(point.code + " · " + point.name) + "</option>"
    ).join("");
    document.querySelector("#context-pos").disabled = points.length === 0;
  }

  async function loadContexts() {
    const result = await originalApi("/api/auth/contexts");
    availableContexts = result.contexts || [];
    document.querySelector("#context-branch").innerHTML = availableContexts.map(item =>
      '<option value="' + item.branch.id + '">' + esc(item.branch.code + " · " + item.branch.name) + "</option>"
    ).join("");
    renderPosOptions();
    const hasPos = availableContexts.some(item => (item.points_of_sale || []).length > 0);
    document.querySelector("#context-result").textContent = hasPos
      ? "Selecione a filial e o PDV para continuar."
      : "Nenhuma filial com PDV ativo está disponível para este usuário.";
    document.querySelector("#context-form button[type=submit]").disabled = !hasPos;
    showContextPanel(true);
  }

  document.querySelector("#context-branch").addEventListener("change", renderPosOptions);
  document.querySelector("#context-form").addEventListener("submit", async event => {
    event.preventDefault();
    const branchId = Number(document.querySelector("#context-branch").value);
    const posId = Number(document.querySelector("#context-pos").value);
    const previousToken = state.token;
    const savedContext = readSavedContext();
    const changingContext = !!(savedContext.branch_id && savedContext.pos_id)
      && (Number(savedContext.branch_id) !== branchId || Number(savedContext.pos_id) !== posId);
    if (changingContext && state.posCart?.length) {
      notice("Finalize ou limpe a venda em andamento antes de trocar de filial ou PDV.", true);
      document.querySelector("#context-result").textContent = "Há itens no carrinho do PDV atual. A troca foi bloqueada para evitar registrar a venda em outro caixa.";
      return;
    }
    if (changingContext) {
      const offlineQueue = await window.AutogestaoOfflineStore.list();
      if (!offlineQueue.ok) {
        notice("A fila local de vendas está ilegível ou indisponível. A troca foi bloqueada para preservar os dados.", true);
        document.querySelector("#context-result").textContent = "O registro local de vendas não pode ser lido. Não troque de filial ou PDV neste dispositivo até a análise dos dados.";
        return;
      }
      if (offlineQueue.items.length) {
        notice("Sincronize ou resolva as vendas pendentes antes de trocar de filial ou PDV.", true);
        document.querySelector("#context-result").textContent = "Há vendas pendentes vinculadas ao caixa original. A troca foi bloqueada para preservar os registros e permitir a sincronização no contexto correto.";
        return;
      }
      const diversosQueue = await window.SermaxDiversosOfflineStore.list();
      if (!diversosQueue.ok) {
        notice("A fila local de DIVERSOS está indisponível. A troca foi bloqueada para preservar os lançamentos.", true);
        document.querySelector("#context-result").textContent = "Não foi possível consultar os lançamentos DIVERSOS locais. Preserve os dados deste dispositivo.";
        return;
      }
      if (diversosQueue.items.length) {
        notice("Sincronize ou resolva os lançamentos DIVERSOS pendentes antes de trocar de filial ou PDV.", true);
        document.querySelector("#context-result").textContent = "Há lançamentos DIVERSOS vinculados ao caixa original. A troca foi bloqueada para preservar os registros.";
        return;
      }
    }
    try {
      const result = await originalApi("/api/auth/context", {
        method: "POST",
        body: JSON.stringify({ branch_id: branchId, pos_id: posId })
      });
      state.token = result.access_token;
      if (changingContext) {
        state.posSaleIdempotencyKey = null;
        state.lastSale = null;
        const resultPanel = document.querySelector("#pos-result");
        if (resultPanel) resultPanel.textContent = "";
      }
      localStorage.setItem("autogestao_token", state.token);
      // A nova sessão deve ser ativada sem aguardar a revogação da anterior.
      const previousRevocation = previousToken
        ? revokeToken(previousToken)
        : Promise.resolve(true);
      localStorage.setItem("autogestao_context", JSON.stringify({ branch_id: branchId, pos_id: posId }));
      await applyPermissionVisibility();
      contextLabel.textContent = "Empresa: " + result.context.company_id + " | Filial: " + result.context.branch_name + " | PDV: " + result.context.pos_name;
      contextPanel.classList.add("hidden");
      showApp(true);
      notice("Contexto operacional selecionado.");
      previousRevocation.then(previousRevoked => {
        if (!previousRevoked) {
          notice("Novo contexto selecionado, mas a sessão anterior não teve revogação confirmada.", true);
        }
      });
      try {
        await originalRefresh();
      } catch (refreshError) {
        notice("Contexto operacional selecionado. Falha ao atualizar os dados da tela: " + refreshError.message, true);
      }
    } catch (error) {
      document.querySelector("#context-result").textContent = error.message;
      notice(error.message, true);
    }
  });

  refresh = async function () {
    const payload = decodePayload(state.token);
    if (!payload) {
      showApp(false);
      return;
    }
    if (payload.typ === "auth") {
      await loadContexts();
      return;
    }
    if (payload.typ === "operational") {
      await applyPermissionVisibility();
      await originalRefresh();
      const saved = readSavedContext();
      contextLabel.textContent = "Sessão operacional ativa | PDV #" + (saved.pos_id || payload.pos_id);
      contextPanel.classList.add("hidden");
      return;
    }
    showApp(false);
  };

  document.querySelector("#logout").onclick = () => {
    const token = state.token;
    state.token = "";
    localStorage.removeItem("autogestao_token");
    localStorage.removeItem("autogestao_context");
    contextPanel.classList.add("hidden");
    contextLabel.textContent = "";
    window.__autogestaoPermissions = [];
    window.__autogestaoRole = "";
    showApp(false);

    if (token) {
      revokeToken(token).then(revoked => {
        if (!revoked) {
          notice("Sessão encerrada neste dispositivo, mas o servidor não confirmou a revogação.", true);
        }
      });
    }
  };

  async function renewContextIfNeeded() {
    if (renewing || !state.token) return;
    const payload = decodePayload(state.token);
    if (!payload || payload.typ !== "operational" || payload.exp - Math.floor(Date.now() / 1000) > 120) return;
    const saved = readSavedContext();
    if (!saved.branch_id || !saved.pos_id) return;
    renewing = true;
    try {
      const result = await originalApi("/api/auth/context/refresh", {
        method: "POST",
        body: JSON.stringify(saved)
      });
      state.token = result.access_token;
      localStorage.setItem("autogestao_token", state.token);
    } catch (error) {
      notice("A sessão operacional expirou. Entre novamente para selecionar o PDV.", true);
      state.token = "";
      localStorage.removeItem("autogestao_token");
      localStorage.removeItem("autogestao_context");
      showApp(false);
    } finally {
      renewing = false;
    }
  }

  window.setInterval(renewContextIfNeeded, 30000);

  const startupToken = window.__autogestaoStartupToken || "";
  if (startupToken) {
    state.token = startupToken;
    localStorage.setItem("autogestao_token", startupToken);
    delete window.__autogestaoStartupToken;
    refresh().catch(error => {
      notice(error.message, true);
      state.token = "";
      localStorage.removeItem("autogestao_token");
      showApp(false);
    });
  }
})();
