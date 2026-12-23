// "Corregir estado" (Mis pedidos): volver atrás un pedido marcado por error,
// con el motivo, sobre POST /orders/<id>/correct-status/. No cambia la tienda.
window.OrderStatusFix = (() => {
  let current = null;
  let onSaved = null;

  const dialog = () => document.getElementById("orderStatusDialog");

  function build() {
    const node = dialog();
    if (node.childElementCount) return;
    node.innerHTML = `
      <form class="new-order-form">
        <header class="new-order-head">
          <h2 id="orderStatusTitle"></h2>
          <p id="orderStatusNote"></p>
        </header>
        <div class="new-order-fields">
          <div class="field">
            <label for="fixStatusSelect">Estado correcto</label>
            <select id="fixStatusSelect"></select>
          </div>
          <div class="field">
            <label for="fixStatusReason">Motivo</label>
            <input type="text" id="fixStatusReason" maxlength="200" placeholder="Se marcó entregado por error" autocomplete="off" />
          </div>
          <p id="orderStatusMsg" class="form-message" style="display:none;"></p>
        </div>
        <div class="form-actions">
          <button type="button" class="btn btn-outline" id="closeOrderStatusBtn">Volver</button>
          <button type="submit" class="btn btn-primary" id="saveOrderStatusBtn">Corregir estado</button>
        </div>
      </form>`;
    document.getElementById("closeOrderStatusBtn").addEventListener("click", () => node.close());
    node.querySelector("form").addEventListener("submit", save);
  }

  function open(order, options = {}) {
    build();
    current = order;
    onSaved = options.onSaved || null;
    document.getElementById("orderStatusTitle").textContent = `Corregir el estado del pedido #${order.external_number || order.id}`;
    document.getElementById("orderStatusNote").textContent = [
      `Ahora está «${order.status_label}».`,
      order.store_connection ? `En ${order.store_name || "tu tienda"} no cambia nada: si allá también está mal, corregilo desde su panel.` : "",
    ].filter(Boolean).join(" ");
    const select = document.getElementById("fixStatusSelect");
    // Del más cercano al actual al más viejo.
    select.replaceChildren(...[...order.correctable_statuses].reverse().map((value) => new Option(STATUS_LABELS[value] || value, value)));
    document.getElementById("fixStatusReason").value = "";
    document.getElementById("orderStatusMsg").style.display = "none";
    dialog().showModal();
  }

  async function save(event) {
    event.preventDefault();
    const reason = document.getElementById("fixStatusReason").value.trim();
    if (!reason) {
      showFieldMessage("orderStatusMsg", "Escribí el motivo.", false);
      return;
    }
    const button = document.getElementById("saveOrderStatusBtn");
    button.disabled = true;
    try {
      const response = await window.Auth.apiFetch(`${window.APP_CONFIG.API_BASE}/orders/${current.id}/correct-status/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ status: document.getElementById("fixStatusSelect").value, reason }),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(getErrorMessage(data, "No se pudo corregir el estado."));
      dialog().close();
      showMessage(`El pedido #${current.external_number || current.id} volvió a «${data.status_label}».`, "success");
      if (onSaved) await onSaved();
    } catch (err) {
      if (err.isSessionExpired) return;
      showFieldMessage("orderStatusMsg", err.message || "No se pudo corregir el estado.", false);
    } finally {
      button.disabled = false;
    }
  }

  return { open };
})();
