// "Corregir dirección" de un pedido que todavía no salió (Mis pedidos): los
// mismos campos de siempre (renderAddressFields, utils.js) sobre
// PATCH /orders/<id>/address/. No cambia la dirección en la tienda.
window.OrderAddress = (() => {
  const PREFIX = "fixAddr";
  let current = null;
  let onSaved = null;

  const dialog = () => document.getElementById("orderAddressDialog");

  function build() {
    const node = dialog();
    if (node.childElementCount) return;
    node.innerHTML = `
      <form method="dialog" class="new-order-form">
        <header class="new-order-head">
          <h2 id="orderAddressTitle"></h2>
          <p id="orderAddressNote"></p>
        </header>
        <div class="new-order-fields">
          <div id="fixAddressFields"></div>
          <p id="orderAddressMsg" class="form-message" style="display:none;"></p>
        </div>
        <div class="form-actions">
          <button type="button" class="btn btn-outline" id="closeOrderAddressBtn">Volver</button>
          <button type="button" class="btn btn-primary" id="saveOrderAddressBtn">Guardar dirección</button>
        </div>
      </form>`;
    renderAddressFields(document.getElementById("fixAddressFields"), PREFIX);
    // El nombre para reconocerla es de la agenda, no del pedido.
    document.getElementById(`${PREFIX}Label`).closest(".field").hidden = true;
    document.getElementById("closeOrderAddressBtn").addEventListener("click", () => node.close());
    document.getElementById("saveOrderAddressBtn").addEventListener("click", save);
  }

  function open(order, options = {}) {
    build();
    current = order;
    onSaved = options.onSaved || null;
    document.getElementById("orderAddressTitle").textContent = `Dirección del pedido #${order.external_number || order.id}`;
    document.getElementById("orderAddressNote").textContent = [
      "Cambia solo este pedido.",
      order.store_connection ? "En tu tienda la dirección sigue como la cargó el comprador." : "",
      order.labels_printed_at ? "Su rótulo ya se imprimió: volvé a imprimirlo después de guardar." : "",
    ].filter(Boolean).join(" ");
    document.getElementById("orderAddressMsg").style.display = "none";
    fillAddressFields(PREFIX, order.address);
    dialog().showModal();
  }

  async function save() {
    const button = document.getElementById("saveOrderAddressBtn");
    const { label, ...payload } = readAddressFields(PREFIX);
    const missing = missingAddressFields(payload);
    if (missing) {
      showFieldMessage("orderAddressMsg", missing, false);
      return;
    }
    button.disabled = true;
    try {
      if (!(await confirmPlace(payload))) return;
      const response = await window.Auth.apiFetch(`${window.APP_CONFIG.API_BASE}/orders/${current.id}/address/`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(getErrorMessage(data, "No se pudo guardar la dirección."));
      dialog().close();
      showMessage(`Dirección del pedido #${current.external_number || current.id} corregida.`, "success");
      if (onSaved) await onSaved();
    } catch (err) {
      if (err.isSessionExpired) return;
      showFieldMessage("orderAddressMsg", err.message || "No se pudo guardar la dirección.", false);
    } finally {
      button.disabled = false;
    }
  }

  return { open };
})();
