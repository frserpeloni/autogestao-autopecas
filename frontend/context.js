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
  const contextPanel = document.createElement("section");
  contextPanel.id = "context-panel";
  contextPanel.className = "panel login hidden";
  contextPanel.innerHTML = '<h2>Selecionar local de operação</h2><p class="hint">Escolha a filial e o PDV autorizados para esta sessão.</p><form id="context-form"><label>Filial<select id="context-branch" required></select></label><label>PDV<select id="context-pos" required></select></label><button type="submit">Entrar no PDV</button></form><p id="context-result" class="result"></p>';
  document.querySelector("#login-panel").after(contextPanel);

  const contextLabel = document.createElement("p");
  contextLabel.id = "active-context";
  contextLabel.className = "hint";
  document.querySelector("#app-panel").prepend(contextLabel);

  const changeContextButton = document.createElement("button");
  changeContextButton.id = "change-context";
  changeContextButton.className = "secondary";
  changeContextButton.type = "button";
  changeContextButton.textContent = "Trocar filial / PDV";
  changeContextButton.hidden = true;
  contextLabel.after(changeContextButton);

  let availableContexts = [];
  let renewing = false;

  function applyRoleVisibility(role) {
    const restrictedTabs = role === "operator" ? ["purchases", "discounts", "payables"] : [];
    document.querySelectorAll("nav button[data-tab]").forEach(button => {
      button.classList.toggle("hidden", restrictedTabs.includes(button.dataset.tab));
    });
  }

  function showContextPanel(show) {
    contextPanel.classList.toggle("hidden", !show);
    document.querySelector("#login-panel").classList.add("hidden");
    document.querySelector("#app-panel").classList.toggle("hidden", show);
    document.querySelector("#logout").classList.toggle("hidden", false);
    changeContextButton.hidden = show;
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

  document.querySelector("#context-branch").addEventListener("change", renderPosOptions);
  document.querySelector("#context-form").addEventListener("submit", async event => {
    event.preventDefault();
    const branchId = Number(document.querySelector("#context-branch").value);
    const posId = Number(document.querySelector("#context-pos").value);
    const previousToken = state.token;
    try {
      const result = await originalApi("/api/auth/context", {
        method: "POST",
        body: JSON.stringify({ branch_id: branchId, pos_id: posId })
      });
      const previousRevoked = await revokeToken(previousToken);
      state.token = result.access_token;
      localStorage.setItem("autogestao_token", state.token);
      localStorage.setItem("autogestao_context", JSON.stringify({ branch_id: branchId, pos_id: posId }));
      contextPanel.classList.add("hidden");
      await originalRefresh();
      applyRoleVisibility(decodePayload(state.token)?.role);
      contextLabel.textContent = "Empresa: " + result.context.company_id + " | Filial: " + result.context.branch_name + " | PDV: " + result.context.pos_name;
      changeContextButton.hidden = false;
      notice(previousRevoked || !previousToken
        ? "Contexto operacional selecionado."
        : "Novo contexto selecionado. A sessão anterior não foi confirmada como revogada.", !previousRevoked && !!previousToken);
    } catch (error) {
      document.querySelector("#context-result").textContent = error.message;
      notice(error.message, true);
    }
  });

  refresh = async function () {
    const payload = decodePayload(state.token);
    if (!payload) {
      showApp(false);
      changeContextButton.hidden = true;
      return;
    }
    if (payload.typ === "auth") {
      await loadContexts();
      return;
    }
    if (payload.typ === "operational") {
      await originalRefresh();
      applyRoleVisibility(payload.role);
      const saved = JSON.parse(localStorage.getItem("autogestao_context") || "{}");
      contextLabel.textContent = "Sessão operacional ativa | PDV #" + (saved.pos_id || payload.pos_id);
      contextPanel.classList.add("hidden");
      changeContextButton.hidden = false;
      return;
    }
    showApp(false);
  };

  changeContextButton.addEventListener("click", async () => {
    try {
      await loadContexts();
    } catch (error) {
      notice(error.message, true);
    }
  });

  document.querySelector("#logout").onclick = async () => {
    const token = state.token;
    await revokeToken(token);
    state.token = "";
    localStorage.removeItem("autogestao_token");
    localStorage.removeItem("autogestao_context");
    contextPanel.classList.add("hidden");
    contextLabel.textContent = "";
    changeContextButton.hidden = true;
    showApp(false);
  };

  async function renewContextIfNeeded() {
    if (renewing || !state.token) return;
    const payload = decodePayload(state.token);
    if (!payload || payload.typ !== "operational" || payload.exp - Math.floor(Date.now() / 1000) > 120) return;
    const saved = JSON.parse(localStorage.getItem("autogestao_context") || "{}");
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
      changeContextButton.hidden = true;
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
      localStorage.removeItem("autogestao_context");
      showApp(false);
    });
  }
})();