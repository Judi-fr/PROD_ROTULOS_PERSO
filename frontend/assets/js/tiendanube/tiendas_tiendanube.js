// Tiendanube en tiendas.html: el botón de conectar y el link de instalación
// para compartir con quien administra la tienda. Se carga DESPUÉS de tiendas.js y usa sus funciones y constantes
// (apiFetch, INTEGRATIONS_API, showConnectResult, connectError, connectStore,
// loadStores, createElement...); tiendas.js llama a lo de acá recién al dibujar
// las tiendas, cuando este archivo ya cargó.
//
// Backend: apps/integrations/providers/tiendanube/.

// Link de instalación para compartir con quien administra la tienda: lo abre
// sin cuenta nuestra y la tienda queda en la cuenta de quien lo generó.
async function createShareLink(platform, button) {
  const label = PLATFORM_LABELS[platform] || platform;
  button.disabled = true;
  try {
    const response = await apiFetch(`${INTEGRATIONS_API}/${platform}/install-share-link/`, { method: "POST" });
    const data = await response.json().catch(() => ({}));
    if (!response.ok || !data.share_url) {
      throw connectError(getErrorMessage(data, `No se pudo generar el link de ${label}.`), response.status);
    }
    const input = document.getElementById("shareTiendanubeUrl");
    input.value = data.share_url;
    document.getElementById("shareTiendanubeResult").hidden = false;
    input.select();
    showConnectResult(
      `Link generado. Vale ${data.expires_in_hours} horas: mandáselo a quien administra la tienda en ${label}.`,
      "success"
    );
  } catch (err) {
    if (err.isSessionExpired) return;
    showConnectResult(
      err.code ? err.message : "No pudimos comunicarnos con el servidor. Revisá tu conexión y probá de nuevo.",
      "error",
      err.code || null
    );
  } finally {
    button.disabled = false;
  }
}

async function copyShareLink() {
  const input = document.getElementById("shareTiendanubeUrl");
  try {
    await navigator.clipboard.writeText(input.value);
    showConnectResult("Link copiado.", "success");
  } catch {
    // Sin permiso de portapapeles (o fuera de HTTPS/localhost): queda
    // seleccionado para copiarlo a mano.
    input.select();
    showConnectResult("No se pudo copiar solo: el link quedó seleccionado, copialo con Ctrl+C.");
  }
}

document
  .getElementById("connectTiendanubeBtn")
  ?.addEventListener("click", (event) => connectStore("tiendanube", { button: event.currentTarget }));
document.getElementById("shareTiendanubeBtn")?.addEventListener("click", (event) =>
  createShareLink("tiendanube", event.currentTarget)
);
document.getElementById("shareTiendanubeCopyBtn")?.addEventListener("click", copyShareLink);

// ---------------------------------------------------------------------------
// Precio del envío en el checkout de Tiendanube
// ---------------------------------------------------------------------------
// Registra la app como medio de envío de la tienda (POST
// stores/<id>/shipping-carrier/): desde ahí el checkout nos pide el precio
// con la tabla de tarifas o el transportista que cotice. Lo decide el
// comerciante, porque le aparece una opción de envío nueva a sus compradores.
// store.checkout_carrier = {registered, has_prices, options}.
function renderCheckoutCarrier(store) {
  const state = store.checkout_carrier || {};
  const wrapper = createElement("div", "store-sender store-checkout-carrier");
  wrapper.appendChild(createElement("h4", "store-sender-title", "Precio del envío en tu checkout"));

  if (!state.has_prices) {
    const help = createElement(
      "p",
      "store-sender-help",
      "Para que tus compradores vean el precio del envío al comprar, primero cargá con qué cotizar: "
    );
    const rates = createElement("a", "store-link", "tus tarifas de envío");
    rates.href = `tarifas_envio.html?store=${encodeURIComponent(store.id)}`;
    const carriers = createElement("a", "store-link", "el precio de un transportista");
    carriers.href = "checkout_transportistas.html";
    help.append(rates, " o ", carriers, ".");
    wrapper.appendChild(help);
  } else if (state.registered) {
    wrapper.appendChild(
      createElement(
        "p",
        "store-sender-help",
        "Activo: el checkout de esta tienda nos pide el precio del envío. Para sacarlo, desactivá la " +
          "opción en tu panel de Tiendanube → Configuración → Medios de envío."
      )
    );
  } else {
    wrapper.appendChild(
      createElement(
        "p",
        "store-sender-help",
        "Tus compradores van a ver nuestra opción de envío al comprar, con el precio de tus tarifas o de tu transportista."
      )
    );
  }

  const feedback = createElement("p", "store-sender-msg");
  feedback.hidden = true;
  const options = state.options || {};
  if (state.registered && options.status === "failed") {
    showFeedback(
      feedback,
      `No pudimos crear las opciones de envío en Tiendanube (sin ellas no se muestra el precio): ${options.error || "sin detalle"}. Probá “Actualizar en Tiendanube”.`,
      false
    );
  } else if (state.registered && (options.inactive || []).length) {
    showFeedback(
      feedback,
      `Apagaste en tu panel de Tiendanube: ${options.inactive.join(", ")}. Esas opciones no se muestran en el checkout.`,
      false
    );
  }
  wrapper.appendChild(feedback);

  if (state.has_prices) {
    const actions = createElement("div", "store-actions");
    const button = createElement(
      "button",
      state.registered ? "btn btn-outline btn-small" : "btn btn-primary btn-small",
      state.registered ? "Actualizar en Tiendanube" : "Mostrar el envío en el checkout"
    );
    button.type = "button";
    button.addEventListener("click", () => registerCheckoutCarrier(store, button, feedback));
    actions.appendChild(button);
    wrapper.appendChild(actions);
  }
  return wrapper;
}

async function registerCheckoutCarrier(store, button, feedback) {
  const state = store.checkout_carrier || {};
  const name = store.name || `la tienda ${store.external_store_id}`;
  if (!state.registered) {
    const confirmed = await appConfirm(
      `¿Mostrar el envío en el checkout de ${name}? Desde ahora tus compradores van a ver nuestra opción ` +
        "de envío con el precio de tus tarifas o de tu transportista.",
      { confirmLabel: "Mostrar en el checkout" }
    );
    if (!confirmed) return;
  }
  button.disabled = true;
  try {
    const response = await apiFetch(`${STORES_URL}${store.id}/shipping-carrier/`, { method: "POST" });
    const data = await response.json().catch(() => ({}));
    if (!response.ok) {
      throw new Error(getErrorMessage(data, "No se pudo registrar el envío en Tiendanube."));
    }
    await loadStores();
    showStoreFeedback(
      store.id,
      ".store-checkout-carrier",
      state.registered
        ? "Listo: actualizamos el envío en Tiendanube."
        : "Listo: el checkout de tu tienda ya nos pide el precio del envío.",
      true
    );
  } catch (err) {
    if (err.isSessionExpired) return;
    showFeedback(feedback, err.message || "No se pudo registrar el envío en Tiendanube.", false);
    button.disabled = false;
  }
}
