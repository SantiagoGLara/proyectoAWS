(() => {
  const apiBase = (window.MEDISTOCK_CONFIG && window.MEDISTOCK_CONFIG.API_BASE_URL) || "";
  let authToken = sessionStorage.getItem("medistock_token") || "";
  let currentUser = null;

  const $ = (id) => document.getElementById(id);

  function showAlert(message, type = "error") {
    const box = $("alert-box");
    box.textContent = message;
    box.className = `alert alert-${type}`;
    box.classList.remove("hidden");
    setTimeout(() => box.classList.add("hidden"), 6000);
  }

  async function apiFetch(path, options = {}) {
    const headers = { "Content-Type": "application/json", ...(options.headers || {}) };
    if (authToken) {
      headers["Authorization"] = `Bearer ${authToken}`;
    }
    const resp = await fetch(`${apiBase}${path}`, { ...options, headers });
    let data = null;
    try {
      data = await resp.json();
    } catch (_) {}
    if (!resp.ok) {
      const detail = (data && data.detail) || `Error HTTP ${resp.status}`;
      const reqId = resp.headers.get("X-Request-ID") || (data && data.request_id) || "";
      throw new Error(reqId ? `${detail} [Request-ID: ${reqId}]` : detail);
    }
    return data;
  }

  function roleLabel(rol) {
    const map = {
      admin_org: "Administrador de organización",
      capturista: "Capturista",
      lector: "Lector"
    };
    return map[rol] || rol;
  }

  function renderSessionUI() {
    if (!currentUser) {
      $("login-view").classList.remove("hidden");
      $("dashboard-view").classList.add("hidden");
      $("session-bar").classList.add("hidden");
      return;
    }

    $("login-view").classList.add("hidden");
    $("dashboard-view").classList.remove("hidden");
    $("session-bar").classList.remove("hidden");

    $("org-badge").textContent = `${currentUser.org_nombre} (${currentUser.org_slug})`;
    $("role-badge").textContent = roleLabel(currentUser.rol);
    $("user-name").textContent = currentUser.nombre;

    const isCapturista = currentUser.rol === "capturista";
    const isAdmin = currentUser.rol === "admin_org";

    $("capturista-create-card").classList.toggle("hidden", !isCapturista);
    $("capturista-mov-card").classList.toggle("hidden", !isCapturista);
    $("tab-usuarios-btn").classList.toggle("hidden", !isAdmin);

    if (!isCapturista) {
      $("readonly-notice").classList.remove("hidden");
      $("readonly-notice-text").textContent = isAdmin
        ? "Su rol Administrador gestiona miembros y roles, consulta el inventario y puede reactivar insumos dados de baja en su organización."
        : "Su rol Lector tiene acceso únicamente de consulta sobre los insumos e historial de su organización.";
    } else {
      $("readonly-notice").classList.add("hidden");
    }
  }

  async function loadInsumos() {
    const items = await apiFetch("/api/insumos");
    const tbody = $("insumos-tbody");
    tbody.innerHTML = "";
    items.forEach((item) => {
      const tr = document.createElement("tr");
      const lowStock = item.stock_actual <= item.stock_minimo;
      const statusBadge = !item.activo
        ? `<span class="badge badge-off">Inactivo</span>`
        : lowStock
          ? `<span class="badge badge-warn">Stock bajo</span>`
          : `<span class="badge badge-ok">Óptimo</span>`;

      const actions = currentUser.rol === "capturista" && item.activo
        ? `<button class="btn btn-secondary btn-sm" data-select-insumo="${item.id}">Mov.</button>
           <button class="btn btn-danger btn-sm" data-deactivate-insumo="${item.id}">Baja</button>`
        : currentUser.rol === "admin_org" && !item.activo
          ? `<button class="btn btn-primary btn-sm" data-reactivate-insumo="${item.id}">Reactivar</button>
             <button class="btn btn-secondary btn-sm" data-view-hist="${item.id}">Historial</button>`
        : `<button class="btn btn-secondary btn-sm" data-view-hist="${item.id}">Historial</button>`;

      tr.innerHTML = `
        <td>${item.id}</td>
        <td><code>${item.codigo}</code></td>
        <td><strong>${escapeHtml(item.nombre)}</strong><br><small class="muted">${escapeHtml(item.categoria)}</small></td>
        <td>${item.stock_actual} ${escapeHtml(item.unidad)}<br><small class="muted">Mín: ${item.stock_minimo}</small></td>
        <td>${statusBadge}</td>
        <td>${actions}</td>
      `;
      tbody.appendChild(tr);
    });
  }

  async function loadHistorial() {
    const insumoId = $("filter-insumo-id").value.trim();
    const qs = insumoId ? `?insumo_id=${encodeURIComponent(insumoId)}` : "";
    const events = await apiFetch(`/api/historial${qs}`);
    const tbody = $("historial-tbody");
    tbody.innerHTML = "";
    events.forEach((ev) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td><small>${escapeHtml(ev.created_at)}</small></td>
        <td><code>${escapeHtml(ev.insumo_codigo)}</code> (#${ev.insumo_id})</td>
        <td><span class="badge badge-role">${escapeHtml(ev.tipo_evento)}</span></td>
        <td>${escapeHtml(ev.actor_email)}</td>
        <td>${escapeHtml(ev.detalle)}</td>
      `;
      tbody.appendChild(tr);
    });
  }

  async function loadUsuarios() {
    if (currentUser.rol !== "admin_org") return;
    const users = await apiFetch("/api/usuarios");
    const tbody = $("usuarios-tbody");
    tbody.innerHTML = "";
    users.forEach((u) => {
      const tr = document.createElement("tr");
      tr.innerHTML = `
        <td>${u.id}</td>
        <td>${escapeHtml(u.nombre)}</td>
        <td><code>${escapeHtml(u.email)}</code></td>
        <td>${escapeHtml(roleLabel(u.rol))}</td>
        <td>${u.activo ? '<span class="badge badge-ok">Activo</span>' : '<span class="badge badge-off">Inactivo</span>'}</td>
      `;
      tbody.appendChild(tr);
    });
  }

  function escapeHtml(text) {
    return String(text)
      .replace(/&/g, "&amp;")
      .replace(/</g, "&lt;")
      .replace(/>/g, "&gt;")
      .replace(/"/g, "&quot;");
  }

  // Event listeners
  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const data = await apiFetch("/api/auth/login", {
        method: "POST",
        body: JSON.stringify({
          email: $("login-email").value.trim(),
          password: $("login-password").value
        })
      });
      authToken = data.access_token;
      sessionStorage.setItem("medistock_token", authToken);
      currentUser = data.user;
      renderSessionUI();
      await Promise.all([loadInsumos(), loadHistorial(), loadUsuarios()]);
      showAlert(`Sesión iniciada en ${currentUser.org_nombre}`, "success");
    } catch (err) {
      showAlert(err.message, "error");
    }
  });

  $("logout-btn").addEventListener("click", () => {
    authToken = "";
    currentUser = null;
    sessionStorage.removeItem("medistock_token");
    renderSessionUI();
  });

  document.querySelectorAll(".tab-btn").forEach((btn) => {
    btn.addEventListener("click", async () => {
      document.querySelectorAll(".tab-btn").forEach((b) => b.classList.remove("active"));
      document.querySelectorAll(".tab-panel").forEach((p) => p.classList.add("hidden"));
      btn.classList.add("active");
      $(btn.dataset.tab).classList.remove("hidden");
      try {
        if (btn.dataset.tab === "tab-historial") await loadHistorial();
        if (btn.dataset.tab === "tab-usuarios") await loadUsuarios();
      } catch (err) {
        showAlert(err.message, "error");
      }
    });
  });

  $("create-insumo-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/api/insumos", {
        method: "POST",
        body: JSON.stringify({
          codigo: $("ins-codigo").value,
          nombre: $("ins-nombre").value,
          categoria: $("ins-categoria").value,
          unidad: $("ins-unidad").value,
          stock_actual: Number($("ins-stock").value),
          stock_minimo: Number($("ins-minimo").value)
        })
      });
      e.target.reset();
      await Promise.all([loadInsumos(), loadHistorial()]);
      showAlert("Insumo registrado y evento auditado en DynamoDB.", "success");
    } catch (err) {
      showAlert(err.message, "error");
    }
  });

  $("create-mov-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      const id = Number($("mov-insumo-id").value);
      await apiFetch(`/api/insumos/${id}/movimientos`, {
        method: "POST",
        body: JSON.stringify({
          tipo: $("mov-tipo").value,
          cantidad: Number($("mov-cantidad").value),
          motivo: $("mov-motivo").value
        })
      });
      $("mov-motivo").value = "";
      await Promise.all([loadInsumos(), loadHistorial()]);
      showAlert("Movimiento aplicado correctamente.", "success");
    } catch (err) {
      showAlert(err.message, "error");
    }
  });

  $("create-usuario-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    try {
      await apiFetch("/api/usuarios", {
        method: "POST",
        body: JSON.stringify({
          nombre: $("usr-nombre").value,
          email: $("usr-email").value,
          password: $("usr-password").value,
          rol: $("usr-rol").value
        })
      });
      e.target.reset();
      await loadUsuarios();
      showAlert("Miembro creado en su organización.", "success");
    } catch (err) {
      showAlert(err.message, "error");
    }
  });

  $("insumos-tbody").addEventListener("click", async (e) => {
    const sel = e.target.dataset.selectInsumo;
    const deact = e.target.dataset.deactivateInsumo;
    const reactivate = e.target.dataset.reactivateInsumo;
    const hist = e.target.dataset.viewHist;
    if (sel) {
      $("mov-insumo-id").value = sel;
    } else if (deact) {
      try {
        await apiFetch(`/api/insumos/${deact}`, { method: "DELETE" });
        await Promise.all([loadInsumos(), loadHistorial()]);
        showAlert("Insumo desactivado.", "success");
      } catch (err) {
        showAlert(err.message, "error");
      }
    } else if (reactivate) {
      try {
        await apiFetch(`/api/insumos/${reactivate}/reactivar`, { method: "POST" });
        await Promise.all([loadInsumos(), loadHistorial()]);
        showAlert("Insumo reactivado.", "success");
      } catch (err) {
        showAlert(err.message, "error");
      }
    } else if (hist) {
      $("filter-insumo-id").value = hist;
      document.querySelector('[data-tab="tab-historial"]').click();
    }
  });

  $("refresh-insumos-btn").addEventListener("click", () => loadInsumos().catch((e) => showAlert(e.message)));
  $("refresh-historial-btn").addEventListener("click", () => loadHistorial().catch((e) => showAlert(e.message)));
  $("refresh-usuarios-btn").addEventListener("click", () => loadUsuarios().catch((e) => showAlert(e.message)));

  // Restaurar sesión si existe token válido
  if (authToken) {
    apiFetch("/api/auth/me")
      .then((user) => {
        currentUser = user;
        renderSessionUI();
        return Promise.all([loadInsumos(), loadHistorial(), loadUsuarios()]);
      })
      .catch(() => {
        authToken = "";
        sessionStorage.removeItem("medistock_token");
        renderSessionUI();
      });
  } else {
    renderSessionUI();
  }
})();
