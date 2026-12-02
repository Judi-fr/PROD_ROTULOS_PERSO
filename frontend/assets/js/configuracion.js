// Configuración (configuracion.html, 2026-12-02): los ajustes del comercio en
// un solo lugar, un grupo por tema. Los grupos y sus funciones los arma el
// backend según los permisos de la persona (build_settings, en la respuesta de
// GET /auth/users/me/dashboard/): acá solo se dibujan.

(function () {
  const DASHBOARD_URL = `${window.APP_CONFIG.API_BASE}/auth/users/me/dashboard/`;
  const box = document.getElementById("settingsGroups");

  function el(tag, className, text) {
    const node = document.createElement(tag);
    if (className) node.className = className;
    if (text !== undefined) node.textContent = text;
    return node;
  }

  function renderGroup(group) {
    const card = el("section", "settings-card");
    card.setAttribute("aria-labelledby", `settings-${group.key}`);
    const head = el("a", "settings-card-head");
    head.href = group.url;
    const icon = el("span", "settings-card-icon");
    icon.innerHTML = `<i class="ph ph-${group.icon}" aria-hidden="true"></i>`;
    const titles = el("span", "settings-card-titles");
    const title = el("h2", "", group.title);
    title.id = `settings-${group.key}`;
    titles.append(title, el("span", "settings-card-text", group.description));
    head.append(icon, titles);
    card.appendChild(head);

    const list = el("ul", "settings-links");
    group.links.forEach((link) => {
      const item = el("li");
      const anchor = el("a", "", link.label);
      anchor.href = link.url;
      anchor.insertAdjacentHTML("beforeend", '<i class="ph ph-caret-right" aria-hidden="true"></i>');
      item.appendChild(anchor);
      list.appendChild(item);
    });
    card.appendChild(list);
    return card;
  }

  async function load() {
    try {
      const response = await window.Auth.apiFetch(DASHBOARD_URL);
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(getErrorMessage(data, "No se pudo cargar la configuración."));
      // Sin comercio no hay nada que configurar: a crear uno o sumarse.
      if (!data.team) {
        window.location.replace("comercio_inicio.html");
        return;
      }
      const groups = Array.isArray(data.settings) ? data.settings : [];
      if (!groups.length) {
        box.innerHTML = appEmptyState({
          icon: "list",
          title: "No hay ajustes para vos",
          text: "Quien administra el comercio maneja su configuración.",
        });
        return;
      }
      box.replaceChildren(...groups.map(renderGroup));
    } catch (err) {
      if (err.isSessionExpired) return;
      box.replaceChildren(el("p", "settings-error", err.message || "No se pudo cargar la configuración."));
    }
  }

  if (!window.Auth.hasSession()) {
    window.location.replace("index.html");
  } else {
    load();
  }
})();
