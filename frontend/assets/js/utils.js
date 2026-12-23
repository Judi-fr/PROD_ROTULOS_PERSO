// Funciones compartidas por varios scripts del frontend (antes copiadas y
// pegadas en cada uno, con pequeñas diferencias entre copias). Se carga
// como script CLÁSICO, siempre después de config.js/auth.js y antes del
// script propio de cada página: sus `function` de nivel superior quedan
// como globales (propiedades de `window`), igual que auth.js.
//
// Un módulo ES (p. ej. assets/js/labels_api.js) no puede recibir un script
// clásico "por delante" en el sentido de import, pero sí lee estas
// funciones desde `window` una vez cargado este archivo (mismo criterio
// que ese módulo ya usa con `window.Auth`, ver auth.js).

// Escapa texto para insertarlo en HTML (texto de nodo O valor de atributo:
// por eso escapa también comillas). Antes había una versión más corta
// (armaba un <div>, le asignaba textContent y leía innerHTML) en un par de
// páginas que NO escapaba comillas/apóstrofes — funcionaba para texto de
// nodo, pero al usarse dentro de un atributo (p. ej. `title="${escapeHtml(x)}"`
// en integraciones.js, con texto de terceros como el cuerpo de un webhook)
// una comilla sin escapar podía cerrar el atributo. Esta versión escapa
// las cinco entidades y es segura en ambos contextos.
function escapeHtml(value) {
  return String(value ?? "").replace(
    /[&<>"']/g,
    (ch) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[ch]
  );
}

// Arma un mensaje de error legible a partir de una respuesta de error de la
// API: string plano, {detail: "..."}, {detail: ["...", "..."]} (varios
// errores) o el primer error de un serializer ({campo: ["error"]}).
function getErrorMessage(data, fallback) {
  if (typeof data === "string") return data;
  if (!data || typeof data !== "object") return fallback;
  if (typeof data.detail === "string") return data.detail;
  if (Array.isArray(data.detail)) return data.detail.join(" ");
  for (const value of Object.values(data)) {
    if (Array.isArray(value) && value.length) return String(value[0]);
    if (typeof value === "string") return value;
  }
  return fallback;
}

// Muestra un mensaje en el <p id="pageMessage" class="page-message"> de la
// página (el mismo elemento/clase en todas las páginas que lo usan; solo
// cambia si arrancan ocultas con `hidden` o con `style="display:none"` —
// esta función cubre ambos casos). dashboard.html tiene su propio elemento
// (id/clase distintos) y su propio showMessage local: no lo reemplaza este.
// Si el aviso quedó fuera de la vista (la acción se hizo más abajo en la
// página), se lleva la página hasta él: un aviso que no se ve es como no
// avisar.
// Si la sesión guardada tiene el permiso. Solo para no ofrecer botones de más
// en las páginas del comercio (las del admin usan canUseUserPermission de
// admin_common.js); el backend vuelve a decidir. Sin lista de permisos (una
// sesión vieja) no se esconde nada.
function sessionHasPermission(key) {
  const user = window.Auth?.getCurrentUser?.();
  const permissions = user && user.permissions;
  return Array.isArray(permissions) ? permissions.includes(key) : true;
}

// Pantalla para la que este usuario no tiene el acceso (<body data-requires="a,b">:
// alcanza con uno). Sin esto, quien llegaba por una dirección guardada veía la
// pantalla vacía o con formularios que después fallaban. Solo presenta: el
// backend rechaza igual. El contenido se esconde en vez de borrarse porque el
// script de la página sigue usando esos elementos, y vuelve si el acceso llega
// mientras está abierta (Auth refresca la sesión al cargar).
function applyPageAccess() {
  const needed = (document.body.dataset.requires || "").split(",").map((key) => key.trim()).filter(Boolean);
  const main = document.querySelector("main");
  if (!needed.length || !main) return;
  const allowed = needed.some(sessionHasPermission);
  let notice = document.getElementById("pageAccessNotice");
  if (!allowed && !notice) {
    notice = document.createElement("div");
    notice.id = "pageAccessNotice";
    notice.innerHTML = appEmptyState({
      icon: "list",
      title: "No tenés acceso a esta pantalla",
      text: "Si la necesitás para tu trabajo, pedile a quien administra el comercio que te dé este acceso.",
      actionLabel: "Volver al panel",
      actionHref: "dashboard.html",
    });
    main.prepend(notice);
  }
  if (notice) notice.hidden = allowed;
  // Con una clase y no con `hidden`: el script de la página sigue mostrando sus
  // avisos (el 403 de lo que pide al cargar) y volvería a dejarlos visibles.
  document.body.classList.toggle("no-page-access", !allowed);
}
document.addEventListener("DOMContentLoaded", applyPageAccess);
window.addEventListener("auth:user-updated", applyPageAccess);

function showMessage(text, type = "error") {
  const el = document.getElementById("pageMessage");
  if (!el) return;
  el.textContent = text;
  el.className = `page-message ${type}`;
  el.hidden = false;
  el.style.display = "block";
  const box = el.getBoundingClientRect();
  if (box.top < 0 || box.bottom > window.innerHeight) {
    el.scrollIntoView({ behavior: "smooth", block: "nearest" });
  }
}

// Formatea una fecha ISO como dd/mm/aaaa hh:mm (es-AR). "-" si no hay
// fecha o no se puede parsear. No es la única función de fecha del
// frontend a propósito: pedidos.js necesita solo la fecha (sin hora) y
// tiendas.js usa un formato corto de Intl distinto — moverlas acá les
// cambiaría lo que ve el usuario, así que quedaron como funciones propias
// de esas páginas.
function formatDate(iso) {
  if (!iso) return "-";
  try {
    return new Date(iso).toLocaleDateString("es-AR", {
      day: "2-digit",
      month: "2-digit",
      year: "numeric",
      hour: "2-digit",
      minute: "2-digit",
    });
  } catch {
    return "-";
  }
}

// La API pagina (PageNumberPagination): {count, next, previous, results}.
// Esta función normaliza tanto una respuesta paginada como un array plano.
function extractResults(data) {
  if (Array.isArray(data)) return data;
  if (data && Array.isArray(data.results)) return data.results;
  return [];
}

// Fecha y hora como dd/mm/aaaa, hh:mm (es-AR). ``empty`` es lo que se
// muestra sin fecha ("Nunca" para un agente que no se conectó).
function formatDateTime(value, empty = "-") {
  if (!value) return empty;
  const date = new Date(value);
  if (Number.isNaN(date.getTime())) return empty;
  return date.toLocaleString("es-AR", {
    day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit",
  });
}

// Quién puso un estado del historial de un pedido (OrderStatusEvent.origin):
// "" si no se sabe (altas y cambios anteriores a que se guardara).
function statusOriginText(event) {
  // Una corrección ("Corregir estado") trae su motivo.
  if (event?.note) return `lo corrigió ${event.actor_name || "alguien del comercio"}: ${event.note}`;
  if (event?.origin === "store") return "lo informó la tienda";
  if (event?.origin === "carrier") return "lo informó el transportista";
  if (event?.origin === "user") return event.actor_name ? `lo cambió ${event.actor_name}` : "se cambió desde la app";
  return "";
}

// "AAAA-MM-DD" de hoy más `days` días, en hora local (toISOString daría la
// fecha en UTC: a la noche, la de mañana).
function localDateValue(days = 0) {
  const date = new Date();
  date.setDate(date.getDate() + days);
  return `${date.getFullYear()}-${String(date.getMonth() + 1).padStart(2, "0")}-${String(date.getDate()).padStart(2, "0")}`;
}

// "Calle 123 — Ciudad, Provincia" de una dirección de la API.
function addressSummary(address) {
  if (!address) return "";
  const street = [address.street, address.number].filter(Boolean).join(" ");
  // La Capital entera no se repite: "CABA, Ciudad Autónoma de Buenos Aires".
  const whole = address.city === "CABA" && address.state === "Ciudad Autónoma de Buenos Aires";
  const city = (whole ? [address.state] : [address.city, address.state]).filter(Boolean).join(", ");
  return [street, city].filter(Boolean).join(" — ");
}

// Campos de una dirección de envío, iguales en Mis direcciones, en "Nuevo
// pedido" (que la puede crear sin salir) y en "Corregir dirección". Cada control
// tiene id ``<prefix><Campo>``. El nombre de quien recibe es obligatorio: sin él
// el rótulo salía dirigido al propio comercio.
const ADDRESS_FIELDS = [
  ["Recipient", "recipient_name", "Nombre de quien recibe", "Mariela Quiroga", true],
  ["Label", "label", "Para reconocerla (opcional)", "Clienta de Mar del Plata", false],
  ["Country", "country", "País", "", true],
  ["State", "state", "Provincia", "", false],
  ["City", "city", "Localidad o barrio", "Mar del Plata", true],
  ["Department", "department", "Comuna o partido", "", false],
  ["Street", "street", "Calle", "Bolívar", true],
  ["Number", "number", "Número", "1187", false],
  ["PostalCode", "postal_code", "Código postal", "7600", true],
  ["Reference", "reference", "Referencia (opcional)", "Timbre azul, portón negro", false],
];
const ADDRESS_SELECTS = ["country", "state", "department"];
const ADDRESS_COUNTRIES = [
  "Argentina", "Bolivia", "Brasil", "Chile", "Colombia", "Ecuador", "España", "Estados Unidos",
  "México", "Paraguay", "Perú", "Uruguay", "Venezuela",
];
// El control de lugares de cada formulario ya dibujado, por prefijo.
const addressPlaces = {};

function renderAddressFields(container, prefix) {
  const field = ([suffix, key, label, placeholder, required]) => {
    const id = `${prefix}${suffix}`;
    const control = ADDRESS_SELECTS.includes(key)
      ? `<select id="${id}"></select>`
      : `<input type="text" id="${id}" placeholder="${escapeHtml(placeholder)}" autocomplete="off"${required ? " required" : ""} />`;
    // Fuera de Argentina no hay lista de provincias: se escribe.
    const free = key === "state" ? `<input type="text" id="${id}Text" aria-label="Provincia o estado" hidden />` : "";
    return `
    <div class="field">
      <label for="${id}">${escapeHtml(label)}</label>
      ${control}${free}
      <p class="place-hint" id="${id}Hint" aria-live="polite" hidden></p>
    </div>`;
  };
  const rows = [];
  for (let i = 0; i < ADDRESS_FIELDS.length; i += 2) {
    rows.push(`<div class="field-row">${field(ADDRESS_FIELDS[i])}${field(ADDRESS_FIELDS[i + 1])}</div>`);
  }
  container.innerHTML = rows.join("");
  document.getElementById(`${prefix}Country`).replaceChildren(...ADDRESS_COUNTRIES.map((name) => new Option(name, name)));
  addressPlaces[prefix] = attachPlaceFields({
    country: `${prefix}Country`,
    state: `${prefix}State`,
    stateText: `${prefix}StateText`,
    city: `${prefix}City`,
    department: `${prefix}Department`,
    street: `${prefix}Street`,
    postal_code: `${prefix}PostalCode`,
  });
}

function readAddressFields(prefix) {
  const payload = {};
  ADDRESS_FIELDS.forEach(([suffix, key]) => {
    payload[key] = (document.getElementById(prefix + suffix)?.value || "").trim();
  });
  return { ...payload, ...addressPlaces[prefix]?.read() };
}

function fillAddressFields(prefix, address) {
  ADDRESS_FIELDS.forEach(([suffix, key]) => {
    const input = document.getElementById(prefix + suffix);
    if (input && !ADDRESS_SELECTS.includes(key)) input.value = (address && address[key]) || "";
  });
  addressPlaces[prefix]?.fill(address || {});
}

// Qué falta para que la dirección sirva en un rótulo ("" si nada).
function missingAddressFields(payload) {
  const missing = ADDRESS_FIELDS.filter(([, key, , , required]) => required && !payload[key]).map(
    ([, , label]) => label.toLowerCase()
  );
  return missing.length ? `Completá: ${missing.join(", ")}.` : "";
}

// ---------------------------------------------------------------------------
// Provincia, localidad, comuna, calle y código postal con opciones oficiales
// (backend: apps/common/geo.py, /api/v1/geo/). Quien decide qué nombre queda y
// qué código postal sirve es el backend; acá solo se muestra.
// ---------------------------------------------------------------------------
const geoCache = new Map();

function geoGet(path) {
  if (!geoCache.has(path)) {
    const request = window.Auth.apiFetch(`${window.APP_CONFIG.API_BASE}/geo/${path}`).then((response) => {
      if (!response.ok) throw new Error(`Error HTTP: ${response.status}`);
      return response.json();
    });
    // Un error no queda guardado: el próximo intento vuelve a pedirlo.
    request.catch(() => geoCache.delete(path));
    geoCache.set(path, request);
  }
  return geoCache.get(path);
}

async function geoCheck(place) {
  const response = await window.Auth.apiFetch(`${window.APP_CONFIG.API_BASE}/geo/check/`, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(place),
  });
  if (!response.ok) throw new Error(`Error HTTP: ${response.status}`);
  return response.json();
}

// Deja un <select> en ``value``, agregándolo si no estaba entre las opciones
// (una dirección vieja, o la lista que todavía no llegó).
function setSelectValue(select, value) {
  if (value && ![...select.options].some((option) => option.value === value)) select.add(new Option(value, value));
  select.value = value || "";
}

// Le da opciones y control a los campos de lugar de un formulario. ``ids``: los
// de ``state``, ``city`` y ``postal_code``, y si existen ``country``,
// ``stateText``, ``department`` y ``street``. El aviso de cada campo va en el
// elemento ``<id>Hint``.
function attachPlaceFields(ids) {
  const node = (key) => (ids[key] ? document.getElementById(ids[key]) : null);
  const { state, stateText, city, department, street, country } = Object.fromEntries(
    ["state", "stateText", "city", "department", "street", "country"].map((key) => [key, node(key)])
  );
  const postalCode = node("postal_code");
  let localities = [];
  let round = 0;
  // El código que completamos nosotros se puede volver a cambiar solo.
  let suggestedCode = "";

  const listFor = (input) => {
    const list = document.createElement("datalist");
    list.id = `${input.id}List`;
    input.after(list);
    input.setAttribute("list", list.id);
    return list;
  };
  const cityList = listFor(city);
  const streetList = street ? listFor(street) : null;

  const isArgentina = () => !country || country.value === "Argentina";
  const hint = (input, text, tone = "") => {
    const el = input && document.getElementById(`${input.id}Hint`);
    if (!el) return;
    el.textContent = text;
    el.className = `place-hint ${tone}`.trim();
    el.hidden = !text;
  };
  const read = () => {
    const place = { state: (isArgentina() || !stateText ? state.value : stateText.value).trim(), city: city.value.trim() };
    place.postal_code = postalCode.value.trim();
    if (country) place.country = country.value;
    if (department) place.department = isArgentina() ? department.value : "";
    return place;
  };

  const drawDepartments = (selected) => {
    if (!department) return;
    const key = normalizeSearch(city.value.trim());
    const here = localities.filter((row) => normalizeSearch(row.name) === key).map((row) => row.department);
    const options = [...new Set(here.length ? here : localities.map((row) => row.department))].sort((a, b) => a.localeCompare(b, "es", { numeric: true }));
    const empty = here.length > 1 && options.length > 1 ? "Elegí cuál…" : "—";
    department.replaceChildren(new Option(empty, ""), ...options.map((name) => new Option(name, name)));
    setSelectValue(department, selected);
  };

  const loadLocalities = async () => {
    const wanted = isArgentina() ? state.value : "";
    let rows = [];
    if (wanted) {
      try {
        rows = (await geoGet(`localities/?state=${encodeURIComponent(wanted)}`)).localities;
      } catch (err) {
        if (err.isSessionExpired) return;
      }
    }
    if ((isArgentina() ? state.value : "") !== wanted) return;
    localities = rows;
    cityList.replaceChildren(
      ...rows.map((row) => {
        const option = new Option(row.department, row.name);
        option.label = row.department;
        return option;
      })
    );
  };

  const suggestPostalCode = () => {
    if (postalCode.value.trim() && postalCode.value.trim() !== suggestedCode) return;
    const key = normalizeSearch(city.value.trim());
    const codes = [...new Set(localities.filter((row) => normalizeSearch(row.name) === key).flatMap((row) => row.postal_codes))];
    suggestedCode = codes.length === 1 ? codes[0] : "";
    postalCode.value = suggestedCode;
  };

  // Le pregunta al backend cómo se llama ese lugar y si el código postal sirve.
  const resolve = async ({ suggest = false } = {}) => {
    const current = ++round;
    if (!isArgentina()) {
      [state, city, postalCode].forEach((input) => hint(input, ""));
      return;
    }
    await loadLocalities();
    if (suggest) suggestPostalCode();
    const sent = read();
    if (!sent.city && !sent.postal_code) {
      drawDepartments("");
      [state, city, postalCode].forEach((input) => hint(input, ""));
      return;
    }
    let result;
    try {
      result = await geoCheck(sent);
    } catch (err) {
      return; // sin el control se puede seguir escribiendo
    }
    // Mientras tanto siguió escribiendo: manda la próxima vuelta.
    if (current !== round || JSON.stringify(read()) !== JSON.stringify(sent)) return;
    const { address, errors, warnings } = result;
    if (address.state !== sent.state) {
      setSelectValue(state, address.state);
      await loadLocalities();
      if (current !== round) return;
      if (suggest) suggestPostalCode();
    }
    if (sent.city && address.city !== sent.city) city.value = address.city;
    drawDepartments(address.department);
    hint(state, errors.state || "", "error");
    hint(city, sent.city && address.city !== sent.city ? `Lo dejamos como «${address.city}».` : "");
    const problem = errors.postal_code || warnings.join(" ");
    if (problem) hint(postalCode, problem, errors.postal_code ? "error" : "warning");
    else if (suggestedCode && postalCode.value === suggestedCode) {
      hint(postalCode, `Es el de ${address.city}. Si es otro, cambialo.`);
    } else hint(postalCode, "");
  };

  const syncCountry = () => {
    const local = isArgentina();
    state.hidden = !local;
    if (stateText) stateText.hidden = local;
    const box = department?.closest(".field");
    if (box) box.hidden = !local;
    if (!local) {
      localities = [];
      cityList.replaceChildren();
      streetList?.replaceChildren();
    }
  };

  let streetTimer = null;
  const suggestStreets = async () => {
    const query = street.value.trim();
    if (!isArgentina() || !state.value || query.length < 3) return;
    const params = new URLSearchParams({ state: state.value, department: department?.value || "", q: query });
    try {
      const { streets } = await geoGet(`streets/?${params}`);
      if (street.value.trim() === query) streetList.replaceChildren(...streets.map((name) => new Option(name, name)));
    } catch (err) {
      // Las calles son solo una ayuda: sin ellas se escribe igual.
    }
  };

  state.replaceChildren(new Option("Elegí la provincia", ""));
  geoGet("provinces/")
    .then(({ provinces }) => {
      const value = state.value;
      state.replaceChildren(new Option("Elegí la provincia", ""), ...provinces.map((row) => new Option(row.name, row.name)));
      setSelectValue(state, value);
    })
    .catch(() => {});
  if (department) department.replaceChildren(new Option("—", ""));

  country?.addEventListener("change", () => {
    syncCountry();
    resolve();
  });
  state.addEventListener("change", () => resolve({ suggest: true }));
  city.addEventListener("change", () => resolve({ suggest: true }));
  postalCode.addEventListener("change", () => resolve());
  street?.addEventListener("input", () => {
    clearTimeout(streetTimer);
    streetTimer = setTimeout(suggestStreets, 300);
  });

  return {
    read,
    resolve,
    fill(address) {
      suggestedCode = "";
      if (country) setSelectValue(country, address.country || "Argentina");
      if (stateText) stateText.value = address.state || "";
      setSelectValue(state, isArgentina() ? address.state : "");
      if (department) setSelectValue(department, address.department);
      city.value = address.city || "";
      postalCode.value = address.postal_code || "";
      syncCountry();
      resolve();
    },
  };
}

// Antes de guardar: ``true`` si se puede. Un error se tira (``throw``) para
// mostrarlo en el formulario; lo dudoso (un código postal que no figura, uno de
// otra provincia) se pregunta. Si el control no responde no frena a nadie: el
// backend igual rechaza lo imposible.
async function confirmPlace(place) {
  let result;
  try {
    result = await geoCheck(place);
  } catch (err) {
    if (err.isSessionExpired) throw err;
    return true;
  }
  const errors = Object.values(result.errors);
  if (errors.length) throw new Error(errors.join(" "));
  if (!result.warnings.length) return true;
  return appConfirm(`¿Guardar igual? ${result.warnings.join(" ")} Con un dato equivocado el paquete puede volver.`, {
    confirmLabel: "Guardar igual",
    cancelLabel: "Corregir",
  });
}

// Mensaje debajo de un formulario (id del elemento), verde si ``ok``.
function showFieldMessage(id, text, ok) {
  const el = document.getElementById(id);
  if (!el) return;
  el.textContent = text;
  el.style.color = ok ? "var(--success-500)" : "var(--danger-500)";
  el.style.display = "block";
}

// Llena un <select> de filtro con las tiendas del comercio más "Pedidos
// cargados a mano", y muestra su campo (``field``, oculto en el HTML). Con
// menos de ``minStores`` tiendas no se muestra: no hay nada que elegir.
async function fillStoreFilter(select, field, { minStores = 1 } = {}) {
  try {
    const response = await window.Auth.apiFetch(`${window.APP_CONFIG.API_BASE}/integrations/stores/`);
    if (!response.ok) return;
    const stores = extractResults(await response.json());
    if (stores.length < minStores) return;
    stores.forEach((store) => {
      const option = document.createElement("option");
      option.value = store.id;
      option.textContent = store.name || `Tienda ${store.external_store_id}`;
      select.appendChild(option);
    });
    const manual = document.createElement("option");
    manual.value = "manual";
    manual.textContent = "Pedidos cargados a mano";
    select.appendChild(manual);
    field.style.display = "";
  } catch (err) {
    if (!err.isSessionExpired) console.error("Error al cargar tiendas:", err);
  }
}

// Botones Anterior/Siguiente de una lista paginada por la API (``data.previous``
// / ``data.next``) dentro de ``container``; ``goTo(página)`` carga otra.
function renderPrevNextPager(container, data, page, goTo) {
  container.innerHTML = "";
  const add = (text, target) => {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = "btn btn-outline btn-small";
    btn.textContent = text;
    btn.addEventListener("click", () => goTo(target));
    container.appendChild(btn);
  };
  if (data.previous) add("Anterior", page - 1);
  if (data.next) add("Siguiente", page + 1);
}

// Descarga un archivo que devolvió la API (export, PDF) sin abrir otra
// pestaña. El nombre sale del Content-Disposition del backend si lo trae.
async function downloadResponse(response, fallbackName) {
  const disposition = response.headers.get("Content-Disposition") || "";
  const match = disposition.match(/filename="?([^";]+)"?/i);
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const link = document.createElement("a");
  link.href = url;
  link.download = match ? match[1] : fallbackName;
  document.body.appendChild(link);
  link.click();
  link.remove();
  setTimeout(() => URL.revokeObjectURL(url), 1000);
}

// Selector de pedidos propios con filtros (tienda, estado, rango de fechas),
// paginado y con selección que sobrevive al cambio de página y de filtro.
// Lo comparten las acciones masivas que trabajan sobre pedidos tildados
// (planilla_retiro.html, estado_pedidos.html); dibuja sus dos tarjetas
// dentro de `root`. Usa las clases de imprimir_rotulos.css, que esas
// páginas cargan. Necesita window.Auth (auth.js).
//
//   const picker = createOrderPicker(root, {
//     statusOptions: [["created,preparing", "Pendientes de despacho"], ...],
//     onSelectionChange: (count) => ...,
//     recentDays: 1,  // arranca con los pedidos de ayer y hoy, y suma los
//                     // atajos de fecha (Hoy, Ayer, Ayer y hoy, Todas)
//   });
//   picker.selectedIds(); picker.clear(); picker.reload();
function createOrderPicker(root, options = {}) {
  const apiBase = window.APP_CONFIG.API_BASE;
  const statusOptions = options.statusOptions || [
    ["created,preparing", "Pendientes de despacho"],
    ["", "Todos"],
    ["created", "Creados"],
    ["preparing", "En preparación"],
    ["dispatched", "Despachados"],
    ["in_transit", "En tránsito"],
  ];
  const selected = new Set();
  let page = 1;
  let hasNext = false;

  root.innerHTML = `
    <section class="profile-card">
      <div class="profile-card-title">Qué pedidos ver</div>
      <div class="profile-card-body">
        <div class="filters-row">
          <div class="field" data-role="storeField" style="display:none;">
            <label>Tienda</label>
            <select data-role="store"><option value="">Todas las tiendas</option></select>
          </div>
          <div class="field">
            <label>Estado</label>
            <select data-role="status"></select>
          </div>
          <div class="field">
            <label>Desde</label>
            <input type="date" data-role="dateFrom" />
          </div>
          <div class="field">
            <label>Hasta</label>
            <input type="date" data-role="dateTo" />
          </div>
        </div>
        <div class="date-shortcuts" data-role="shortcuts" role="group" aria-label="Atajos de fecha" hidden></div>
        <p class="filters-hint">
          El rango acota por fecha de alta del pedido. Filtrá y usá
          "Seleccionar todos" para no tildarlos de a uno.
        </p>
      </div>
    </section>
    <section class="profile-card">
      <div class="profile-card-title">
        <span>Pedidos</span>
        <span class="selection-count" data-role="count">0 seleccionados</span>
      </div>
      <div class="profile-card-body">
        <div class="select-all-row">
          <input type="checkbox" data-role="selectAll" id="pickerSelectAll" />
          <label for="pickerSelectAll">Seleccionar todos los de esta página</label>
        </div>
        <div data-role="list" class="print-order-list">
          <p class="empty-state"><span class="app-skeleton" role="status" aria-label="Cargando…"><span></span><span></span><span></span></span></p>
        </div>
        <div class="pager" data-role="pager" style="display:none;">
          <button type="button" class="btn btn-outline btn-small" data-role="prev">Anterior</button>
          <span data-role="pageInfo"></span>
          <button type="button" class="btn btn-outline btn-small" data-role="next">Siguiente</button>
        </div>
      </div>
    </section>
  `;
  const el = (role) => root.querySelector(`[data-role="${role}"]`);
  statusOptions.forEach(([value, label]) => {
    const option = document.createElement("option");
    option.value = value;
    option.textContent = label;
    el("status").appendChild(option);
  });

  // Atajos de fecha: [texto, desde, hasta] en días desde hoy (null = sin límite).
  const DATE_SHORTCUTS = [["Ayer y hoy", -1, 0], ["Ayer", -1, -1], ["Hoy", 0, 0], ["Últimos 7 días", -6, 0], ["Todas las fechas", null, null]];
  const shortcutValue = (days) => (days === null ? "" : localDateValue(days));

  function setDates(from, to) {
    el("dateFrom").value = shortcutValue(from);
    el("dateTo").value = shortcutValue(to);
    syncShortcuts();
  }

  function syncShortcuts() {
    el("shortcuts").querySelectorAll("button").forEach((button, index) => {
      const [, from, to] = DATE_SHORTCUTS[index];
      const active = el("dateFrom").value === shortcutValue(from) && el("dateTo").value === shortcutValue(to);
      button.setAttribute("aria-pressed", String(active));
    });
  }

  function showAllDates() {
    page = 1;
    setDates(null, null);
    load();
  }

  if (options.recentDays) {
    DATE_SHORTCUTS.forEach(([label, from, to]) => {
      const button = document.createElement("button");
      button.type = "button";
      button.className = "date-shortcut";
      button.textContent = label;
      button.addEventListener("click", () => {
        page = 1;
        setDates(from, to);
        load();
      });
      el("shortcuts").appendChild(button);
    });
    el("shortcuts").hidden = false;
    setDates(-options.recentDays, 0);
  }

  function updateCount() {
    const count = selected.size;
    el("count").textContent = count === 1 ? "1 seleccionado" : `${count} seleccionados`;
    if (options.onSelectionChange) options.onSelectionChange(count);
  }

  // Todo lo que viene de una tienda es texto de terceros: se escapa siempre.
  function render(orders) {
    const list = el("list");
    if (!orders.length) {
      list.innerHTML = '<p class="empty-state">No hay pedidos con estos filtros.</p>';
      // Con el rango de ayer y hoy puesto solo, una lista vacía parecía que
      // faltaban pedidos: se ofrece quitarlo ahí mismo.
      if (options.recentDays && (el("dateFrom").value || el("dateTo").value)) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "btn btn-outline btn-small";
        button.textContent = "Ver todas las fechas";
        button.addEventListener("click", showAllDates);
        list.firstElementChild.append(document.createElement("br"), button);
      }
      return;
    }
    list.innerHTML = "";
    orders.forEach((order) => {
      const row = document.createElement("label");
      row.className = "print-order";
      const number = order.external_number || order.id;
      const recipient = order.address?.recipient_name || "";
      const store = order.store_connection
        ? `<span class="store-tag">${escapeHtml(order.store_name || "Tienda")}</span>`
        : "";
      const tracking = order.tracking_number
        ? ` · Seguimiento ${escapeHtml(order.tracking_number)}`
        : "";
      row.innerHTML = `
        <input type="checkbox" value="${escapeHtml(order.id)}" ${selected.has(order.id) ? "checked" : ""} />
        <span class="print-order-body">
          <span class="print-order-title">Pedido #${escapeHtml(number)}${store}</span>
          <span class="print-order-meta">${escapeHtml(recipient)}${recipient ? " · " : ""}${escapeHtml(addressSummary(order.address))}</span>
          <span class="print-order-meta">${escapeHtml(formatDate(order.created_at))} · ${escapeHtml(order.status_label || order.status)}${tracking}</span>
        </span>
      `;
      row.querySelector("input").addEventListener("change", (event) => {
        if (event.target.checked) selected.add(order.id);
        else selected.delete(order.id);
        updateCount();
      });
      list.appendChild(row);
    });
  }

  async function load() {
    const params = new URLSearchParams({ page: String(page) });
    const filters = currentFilters();
    Object.entries(filters).forEach(([key, value]) => params.set(key, value));
    try {
      const response = await window.Auth.apiFetch(`${apiBase}/orders/?${params}`);
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(getErrorMessage(data, "No se pudieron cargar los pedidos."));
      render(extractResults(data));
      hasNext = Boolean(data.next);
      el("pager").style.display = hasNext || page > 1 ? "flex" : "none";
      el("pageInfo").textContent = `Página ${page}`;
      el("prev").disabled = page <= 1;
      el("next").disabled = !hasNext;
      el("selectAll").checked = false;
    } catch (err) {
      if (err.isSessionExpired) return;
      el("list").innerHTML = `<p class="empty-state">${escapeHtml(err.message)}</p>`;
    }
  }

  function currentFilters() {
    const filters = {};
    const map = { store: "store", status: "status", date_from: "dateFrom", date_to: "dateTo" };
    Object.entries(map).forEach(([key, role]) => {
      const value = el(role).value;
      if (value) filters[key] = value;
    });
    return filters;
  }

  async function loadStores() {
    try {
      const response = await window.Auth.apiFetch(`${apiBase}/integrations/stores/`);
      if (!response.ok) return;
      const stores = extractResults(await response.json());
      if (!stores.length) return;
      const select = el("store");
      stores.forEach((store) => {
        const option = document.createElement("option");
        option.value = store.id;
        option.textContent = store.name || `Tienda ${store.external_store_id}`;
        select.appendChild(option);
      });
      const manual = document.createElement("option");
      manual.value = "manual";
      manual.textContent = "Pedidos cargados a mano";
      select.appendChild(manual);
      el("storeField").style.display = "";
    } catch (err) {
      if (!err.isSessionExpired) console.error("Error al cargar tiendas:", err);
    }
  }

  ["store", "status", "dateFrom", "dateTo"].forEach((role) => {
    el(role).addEventListener("change", () => {
      page = 1;
      syncShortcuts();
      load();
    });
  });
  el("selectAll").addEventListener("change", (event) => {
    el("list").querySelectorAll("input[type=checkbox]").forEach((checkbox) => {
      checkbox.checked = event.target.checked;
      const id = Number(checkbox.value);
      if (event.target.checked) selected.add(id);
      else selected.delete(id);
    });
    updateCount();
  });
  el("prev").addEventListener("click", () => {
    if (page > 1) {
      page -= 1;
      load();
    }
  });
  el("next").addEventListener("click", () => {
    if (hasNext) {
      page += 1;
      load();
    }
  });

  loadStores().then(load);
  updateCount();

  return {
    selectedIds: () => Array.from(selected),
    clear() {
      selected.clear();
      updateCount();
    },
    reload: load,
    filters: currentFilters,
  };
}

// Detalle de una acción masiva ({updated, failed, results: [{number, ok,
// detail}]}, ver apps.orders.bulk_views): lista solo los pedidos que NO se
// pudieron actualizar y por qué. Los que salieron bien ya los resume el
// aviso de la página.
function renderBulkResult(container, data) {
  container.innerHTML = "";
  const failed = (data?.results || []).filter((item) => !item.ok);
  if (!failed.length) return;
  const box = document.createElement("div");
  box.className = "bulk-result";
  const title = document.createElement("p");
  title.className = "bulk-result-title";
  title.textContent =
    failed.length === 1 ? "1 pedido no se actualizó:" : `${failed.length} pedidos no se actualizaron:`;
  const list = document.createElement("ul");
  failed.forEach((item) => {
    const li = document.createElement("li");
    li.textContent = `#${item.number}: ${item.detail}`;
    list.appendChild(li);
  });
  box.append(title, list);
  container.appendChild(box);
}

// Datos de la cuenta (GET /auth/me/account/, organizacion.html): las
// preferencias que otras pantallas usan como valor inicial. Una sola consulta
// por página; sin permiso o sin datos devuelve {}.
let accountSettingsPromise = null;
function loadAccountSettings() {
  if (!accountSettingsPromise) {
    accountSettingsPromise = window.Auth.apiFetch(`${window.APP_CONFIG.API_BASE}/auth/me/account/`)
      .then((response) => (response.ok ? response.json() : {}))
      .catch((err) => {
        if (err.isSessionExpired) throw err;
        return {};
      });
  }
  return accountSettingsPromise;
}

// Sugerencias para un campo de texto de transportista: los del catálogo
// global (transportistas sin API, catalogos.html) y los que tienen API. Sigue
// siendo texto libre: es una ayuda para escribir siempre igual el mismo
// nombre, y al despachar el backend lo normaliza al del catálogo.
let carrierNamesPromise = null;
function loadCarrierNames() {
  if (!carrierNamesPromise) {
    const base = window.APP_CONFIG.API_BASE;
    const read = (url) =>
      window.Auth.apiFetch(url)
        .then((response) => (response.ok ? response.json() : []))
        .catch(() => []);
    carrierNamesPromise = Promise.all([read(`${base}/carriers/manual-carriers/`), read(`${base}/carriers/`)]).then(
      ([manual, withApi]) => {
        const names = [...extractResults(manual), ...extractResults(withApi)]
          .map((carrier) => carrier.name)
          .filter(Boolean);
        return [...new Set(names)].sort((a, b) => a.localeCompare(b, "es"));
      }
    );
  }
  return carrierNamesPromise;
}

async function attachCarrierSuggestions(input) {
  if (!input) return;
  const names = await loadCarrierNames();
  let list = document.getElementById("carrierSuggestions");
  if (!list) {
    list = document.createElement("datalist");
    list.id = "carrierSuggestions";
    document.body.appendChild(list);
  }
  list.innerHTML = names.map((name) => `<option value="${escapeHtml(name)}"></option>`).join("");
  input.setAttribute("list", list.id);
  input.setAttribute("autocomplete", "off");
}

// --- Perfil personal (foto, nombre para mostrar, puesto) ----------------------
// ``person`` es un usuario o un miembro del equipo: ``photo`` (la que subió),
// ``picture`` (la de Google, solo al entrar con Google) o, sin ninguna, el
// círculo con sus iniciales, dibujado acá. Antes era api.dicebear.com con el
// email en la URL: cada página le mandaba a un tercero el email de cada persona.

function initialsAvatarUrl(name, seed) {
  const words = String(name || "").replace(/@.*/, "").split(/[^\p{L}\p{N}]+/u).filter(Boolean);
  const initials = (words.length > 1 ? words[0][0] + words[1][0] : (words[0] || "?").slice(0, 2)).toUpperCase();
  let hash = 0;
  for (const ch of String(seed || name || "")) hash = (hash * 31 + ch.codePointAt(0)) >>> 0;
  const svg = `<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 64 64">`
    + `<rect width="64" height="64" fill="hsl(${hash % 360},24%,40%)"/>`
    + `<text x="32" y="32" dy=".35em" text-anchor="middle" font-family="Geist,Arial,sans-serif" font-size="26" font-weight="700" fill="#fff">${escapeHtml(initials)}</text></svg>`;
  return `data:image/svg+xml;charset=utf-8,${encodeURIComponent(svg)}`;
}

function personAvatarUrl(person) {
  const p = person || {};
  // El color sale del email (no cambia si la persona cambia su nombre).
  return p.photo || p.picture || initialsAvatarUrl(p.display_name || p.email, p.email);
}

function personAvatar(person, className = "person-avatar") {
  const img = document.createElement("img");
  img.className = className;
  img.alt = "";
  img.loading = "lazy";
  img.src = personAvatarUrl(person);
  return img;
}

// --- Comercios con equipo (equipo.html, perfiles_equipo.html) ---------------
// Los accesos que el dueño reparte vienen del backend (GET /team/ → accesses,
// {clave: etiqueta}); acá solo se dibujan como tildes y se leen.

// Dibuja una tilde por acceso dentro de ``container``. ``selected``: claves
// tildadas. ``options.allowed``: si viene, las que no están ahí salen
// deshabilitadas (no se puede dar lo que uno no tiene; el backend lo vuelve
// a chequear).
function renderAccessCheckboxes(container, accesses, selected, options = {}) {
  const chosen = new Set(selected || []);
  const allowed = options.allowed ? new Set(options.allowed) : null;
  container.innerHTML = "";
  container.classList.add("access-grid");
  Object.entries(accesses || {}).forEach(([key, label]) => {
    const row = document.createElement("label");
    row.className = "access-option";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.value = key;
    box.checked = chosen.has(key);
    box.disabled = Boolean(options.disabled) || (allowed !== null && !allowed.has(key));
    const text = document.createElement("span");
    text.textContent = label;
    row.append(box, text);
    container.appendChild(row);
  });
}

function readAccessCheckboxes(container) {
  return [...container.querySelectorAll("input[type=checkbox]:checked")].map((box) => box.value);
}

// "Todas las tiendas" o algunas. ``stores``: [{id, name, platform}].
function renderStoreChoice(container, stores, choice = {}) {
  const allStores = choice.allStores !== false;
  const ids = new Set(choice.storeIds || []);
  const name = `stores-${Math.random().toString(36).slice(2)}`;
  container.innerHTML = `
    <label class="access-option"><input type="radio" name="${name}" value="all" ${allStores ? "checked" : ""} /> <span>Todas las tiendas (también las que se conecten después)</span></label>
    <label class="access-option"><input type="radio" name="${name}" value="some" ${allStores ? "" : "checked"} /> <span>Solo algunas</span></label>
    <div class="store-pick" ${allStores ? "hidden" : ""}></div>`;
  const pick = container.querySelector(".store-pick");
  if (!stores || !stores.length) {
    pick.innerHTML = '<p class="access-muted">El comercio todavía no tiene tiendas conectadas.</p>';
  }
  (stores || []).forEach((store) => {
    const row = document.createElement("label");
    row.className = "access-option";
    const box = document.createElement("input");
    box.type = "checkbox";
    box.value = store.id;
    box.checked = ids.has(store.id);
    const text = document.createElement("span");
    text.textContent = store.name || `Tienda ${store.id}`;
    row.append(box, text);
    pick.appendChild(row);
  });
  container.querySelectorAll(`input[name=${name}]`).forEach((radio) =>
    radio.addEventListener("change", () => {
      pick.hidden = container.querySelector(`input[name=${name}]:checked`).value === "all";
    })
  );
}

function readStoreChoice(container) {
  const all = container.querySelector("input[type=radio]:checked")?.value !== "some";
  const storeIds = all
    ? []
    : [...container.querySelectorAll(".store-pick input:checked")].map((box) => Number(box.value));
  return { all_stores: all, store_ids: storeIds };
}

// ---------------------------------------------------------------------------
// Diálogos propios en vez de alert()/confirm()/prompt() del navegador: la
// ventana gris del navegador no se parece a la app, en algunos navegadores
// trae "Esta página dice…" con la dirección y se puede silenciar para
// siempre. Devuelven promesas, así que se usan con await:
//   if (!(await appConfirm("¿Eliminar «X»?"))) return;
// Sin `confirmLabel`, el botón toma el verbo de la pregunta ("¿Eliminar…"
// → "Eliminar") y es rojo si es uno de los que borran o cortan algo. El
// botón para no hacer nada dice "Volver" y no "Cancelar": varias preguntas
// son "¿Cancelar el pedido?" y quedarían dos botones "Cancelar".
// Los estilos están en assets/css/ui.css, que cargan todas las páginas.
// ---------------------------------------------------------------------------
const APP_DIALOG_DANGER_VERBS = [
  "eliminar", "borrar", "quitar", "cancelar", "desactivar", "archivar",
  "revocar", "desconectar", "dejar", "mover", "transferir",
];

// Arma y abre el diálogo; resuelve con el valor del botón tocado (o con
// `cancelValue` si se cierra con Esc).
function openAppDialog({ title, text, tone, buttons, input, cancelValue }) {
  return new Promise((resolve) => {
    const dialog = document.createElement("dialog");
    dialog.className = `app-dialog${tone ? ` app-dialog-${tone}` : ""}`;
    const body = document.createElement("div");
    body.className = "app-dialog-body";
    if (title) {
      const h = document.createElement("h2");
      h.className = "app-dialog-title";
      h.textContent = title;
      body.appendChild(h);
    }
    if (text) {
      const p = document.createElement("p");
      p.className = "app-dialog-text";
      p.textContent = text;
      body.appendChild(p);
    }
    let field = null;
    if (input) {
      field = document.createElement("input");
      field.type = "text";
      field.className = "app-dialog-input";
      field.value = input.value || "";
      field.setAttribute("aria-label", title || text || "Valor");
      body.appendChild(field);
    }
    const actions = document.createElement("div");
    actions.className = "app-dialog-actions";
    let primary = null;
    let done = false;
    const finish = (value) => {
      if (done) return;
      done = true;
      dialog.close();
      dialog.remove();
      resolve(value);
    };
    buttons.forEach((b) => {
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = `app-dialog-btn app-dialog-btn-${b.kind}`;
      btn.textContent = b.label;
      btn.addEventListener("click", () => finish(b.value === "input" ? field.value : b.value));
      actions.appendChild(btn);
      if (b.kind !== "secondary") primary = btn;
    });
    dialog.append(body, actions);
    dialog.addEventListener("cancel", (e) => {
      e.preventDefault();
      finish(cancelValue);
    });
    if (field) {
      field.addEventListener("keydown", (e) => {
        if (e.key === "Enter") {
          e.preventDefault();
          finish(field.value);
        }
      });
    }
    document.body.appendChild(dialog);
    dialog.showModal();
    if (field) {
      field.focus();
      field.select();
    } else if (primary) {
      primary.focus();
    }
  });
}

// Separa "¿Pregunta?\n\nDetalle" en título y texto, para que la pregunta
// se lea como título y el detalle debajo.
function splitDialogMessage(message) {
  const text = String(message ?? "");
  const cut = text.indexOf("\n\n");
  if (cut > 0) return { title: text.slice(0, cut), text: text.slice(cut + 2) };
  const q = text.indexOf("?");
  if (text.startsWith("¿") && q > 0 && q < text.length - 1) {
    return { title: text.slice(0, q + 1), text: text.slice(q + 1).trim() };
  }
  return { title: text, text: "" };
}

function appConfirm(message, options = {}) {
  const { title, text } = splitDialogMessage(message);
  const verb = (String(message).match(/^¿\s*([A-Za-zÁÉÍÓÚáéíóúñÑ]+)/) || [])[1] || "";
  const danger = options.danger ?? APP_DIALOG_DANGER_VERBS.includes(verb.toLowerCase());
  const label = options.confirmLabel || (verb ? verb[0].toUpperCase() + verb.slice(1).toLowerCase() : "Aceptar");
  return openAppDialog({
    title,
    text,
    cancelValue: false,
    buttons: [
      { label: options.cancelLabel || "Volver", kind: "secondary", value: false },
      { label, kind: danger ? "danger" : "primary", value: true },
    ],
  });
}

// Aviso con un solo botón. `tone`: "error" (por defecto) | "success" | "info".
function appAlert(message, options = {}) {
  const tone = options.tone || "error";
  const { title, text } = splitDialogMessage(message);
  return openAppDialog({
    title: options.title || title,
    text: options.title ? String(message) : text,
    tone,
    cancelValue: undefined,
    buttons: [{ label: "Entendido", kind: "primary", value: undefined }],
  });
}

// Pide un texto; resuelve con el texto o con null si se vuelve atrás (igual
// que window.prompt).
function appPrompt(message, defaultValue = "", options = {}) {
  return openAppDialog({
    title: message,
    text: options.text || "",
    input: { value: defaultValue },
    cancelValue: null,
    buttons: [
      { label: "Volver", kind: "secondary", value: null },
      { label: options.confirmLabel || "Aceptar", kind: "primary", value: "input" },
    ],
  });
}

// ---------------------------------------------------------------------------
// Estados de carga y de lista vacía (estilos en assets/css/ui.css).
// appSkeleton(): barras grises animadas mientras llega la respuesta, en vez
// de un "Cargando..." suelto. appEmptyState(): qué significa que no haya nada
// y, cuando corresponde, el botón para empezar.
// ---------------------------------------------------------------------------
function appSkeleton() {
  return '<span class="app-skeleton" role="status" aria-label="Cargando…"><span></span><span></span><span></span></span>';
}

// Íconos de línea propios (no todas las páginas cargan la fuente de íconos).
// Ícono de cada lista vacía (Phosphor).
const APP_EMPTY_ICONS = {
  box: "package",
  store: "storefront",
  printer: "printer",
  doc: "file-text",
  check: "check-circle",
  list: "list-bullets",
  search: "magnifying-glass",
};

function appEmptyState({ icon = "list", title, text = "", actionLabel = "", actionHref = "" } = {}) {
  const action = actionLabel && actionHref
    ? `<a class="app-empty-action" href="${escapeHtml(actionHref)}">${escapeHtml(actionLabel)}</a>`
    : "";
  const iconName = APP_EMPTY_ICONS[icon] || APP_EMPTY_ICONS.list;
  return `<div class="app-empty">
    <span class="app-empty-icon" aria-hidden="true"><i class="ph ph-${iconName}"></i></span>
    <p class="app-empty-title">${escapeHtml(title)}</p>
    ${text ? `<p class="app-empty-text">${escapeHtml(text)}</p>` : ""}
    ${action}
  </div>`;
}

// ---------------------------------------------------------------------------
// Botón ocupado mientras se envía un formulario. Muchos formularios no
// bloqueaban su botón: un doble clic creaba dos veces lo mismo y nada decía
// que se estaba guardando. Esto lo hace para TODOS los formularios que no lo
// hacen ya por su cuenta:
// - corre en la fase de burbuja del documento, o sea DESPUÉS del manejador
//   propio del formulario; si ese manejador ya desactivó el botón (los que
//   ponen su propio "Conectando…"), no se toca nada;
// - si el formulario se maneja por JS (preventDefault), el botón queda
//   desactivado con un texto según la acción hasta que terminan los pedidos
//   al servidor que arrancaron con él (se cuentan los fetch en curso), o
//   enseguida si no arrancó ninguno (p. ej. falló una validación).
// ---------------------------------------------------------------------------
(function setupBusySubmitButtons() {
  if (window.__busySubmitReady || typeof window.fetch !== "function") return;
  window.__busySubmitReady = true;

  let pending = 0;
  const busyButtons = new Set();
  const nativeFetch = window.fetch.bind(window);
  window.fetch = (...args) => {
    pending += 1;
    return nativeFetch(...args).finally(() => {
      pending -= 1;
      setTimeout(releaseIfIdle, 0);
    });
  };

  function busyLabel(text) {
    const t = text.toLowerCase();
    if (/buscar|filtrar/.test(t)) return "Buscando…";
    if (/conectar|vincular/.test(t)) return "Conectando…";
    if (/ingresar|iniciar|entrar/.test(t)) return "Ingresando…";
    if (/invitar|enviar|mandar/.test(t)) return "Enviando…";
    if (/crear|agregar|generar|registr/.test(t)) return "Creando…";
    if (/importar|subir|cargar/.test(t)) return "Subiendo…";
    return "Guardando…";
  }

  function releaseIfIdle() {
    if (pending > 0) return;
    busyButtons.forEach((button) => {
      button.disabled = false;
      button.removeAttribute("aria-busy");
      if (button.dataset.idleLabel !== undefined) {
        button.textContent = button.dataset.idleLabel;
        delete button.dataset.idleLabel;
      }
    });
    busyButtons.clear();
  }

  document.addEventListener("submit", (event) => {
    if (!event.defaultPrevented) return; // envío normal del navegador: se va de la página
    const button = event.submitter || event.target.querySelector('[type="submit"]');
    if (!button || button.disabled || busyButtons.has(button)) return;
    button.disabled = true;
    button.setAttribute("aria-busy", "true");
    // Solo se cambia el texto de botones de texto plano (sin ícono adentro).
    if (button.tagName === "BUTTON" && !button.children.length && button.textContent.trim()) {
      button.dataset.idleLabel = button.textContent;
      button.textContent = busyLabel(button.textContent);
    }
    busyButtons.add(button);
    // Si el manejador no pidió nada al servidor, se libera enseguida.
    setTimeout(releaseIfIdle, 60);
  });
})();

// --- Editor de perfiles del equipo (2026-10-21) ---------------------------
// El mismo diseño que roles.html: perfiles a la izquierda (con "Nuevo
// perfil" al pie), y a la derecha el nombre y los accesos del elegido, con
// Guardar/Descartar que solo se activan con cambios. Lo usan la pestaña
// Perfiles de equipo.html (el comercio) y roles.html → Perfiles de los
// comercios (el admin, para cualquier comercio). Quien lo usa pone los datos
// y las llamadas a la API:
//   catalog  {clave: "Ver pedidos", ...}
//   allowed  claves que puede dar quien edita, o null (todas)
//   save(profile|null, {name, accesses}) → perfil guardado (null = crear)
//   remove(profile) → promesa
// Devuelve {update(profiles)} para dibujar la lista (conserva el elegido).
function createProfileEditor(root, { catalog, allowed = null, save, remove }) {
  root.classList.add("pe");
  root.innerHTML = `
    <aside class="pe-card pe-side">
      <div class="pe-title">Perfiles</div>
      <div class="pe-list" role="list"></div>
      <form class="pe-create">
        <label>Nuevo perfil</label>
        <div class="pe-create-row">
          <input type="text" maxlength="60" placeholder="Ej: Depósito" />
          <button type="submit" class="pe-btn pe-btn-primary">Crear</button>
        </div>
      </form>
    </aside>
    <section class="pe-card pe-detail">
      <div class="pe-detail-head">
        <label class="pe-name-label">Nombre
          <input type="text" class="pe-name" maxlength="60" />
        </label>
        <span class="pe-count"></span>
      </div>
      <div class="pe-toolbar"><button type="button" class="pe-link pe-toggle-all"></button></div>
      <div class="pe-accesses"></div>
      <div class="pe-actions">
        <span class="pe-dirty" hidden>Hay cambios sin guardar</span>
        <button type="button" class="pe-btn pe-btn-danger pe-delete">Borrar perfil</button>
        <button type="button" class="pe-btn pe-discard">Descartar</button>
        <button type="button" class="pe-btn pe-btn-primary pe-save">Guardar cambios</button>
      </div>
    </section>`;
  const listEl = root.querySelector(".pe-list");
  const detail = root.querySelector(".pe-detail");
  const nameInput = root.querySelector(".pe-name");
  const accessesEl = root.querySelector(".pe-accesses");
  const countEl = root.querySelector(".pe-count");
  const toggleAll = root.querySelector(".pe-toggle-all");
  const saveBtn = root.querySelector(".pe-save");
  const discardBtn = root.querySelector(".pe-discard");
  const deleteBtn = root.querySelector(".pe-delete");
  const dirtyNote = root.querySelector(".pe-dirty");
  let profiles = [];
  let selected = null;

  const boxes = () => [...accessesEl.querySelectorAll("input")];
  const editable = () => boxes().filter((box) => !box.disabled);

  function isDirty() {
    if (!selected) return false;
    const now = readAccessCheckboxes(accessesEl).sort().join();
    return nameInput.value.trim() !== selected.name || now !== [...selected.accesses].sort().join();
  }

  function refresh() {
    const total = boxes().length;
    countEl.textContent = selected ? `${readAccessCheckboxes(accessesEl).length} de ${total} accesos` : "";
    const free = editable();
    toggleAll.hidden = !free.length;
    toggleAll.textContent = free.length && free.every((box) => box.checked) ? "Desmarcar todos" : "Marcar todos";
    const dirty = isDirty();
    saveBtn.disabled = !dirty;
    discardBtn.disabled = !dirty;
    dirtyNote.hidden = !dirty;
  }

  function show(profile) {
    selected = profile;
    detail.hidden = !profile;
    listEl.querySelectorAll(".pe-item").forEach((item) => {
      item.classList.toggle("active", Boolean(profile) && item.dataset.id === String(profile.id));
    });
    if (!profile) return;
    nameInput.value = profile.name;
    renderAccessCheckboxes(accessesEl, catalog, profile.accesses, { allowed });
    accessesEl.querySelectorAll("input").forEach((box) => box.addEventListener("change", refresh));
    refresh();
  }

  async function choose(profile) {
    if (selected && profile && selected.id === profile.id) return;
    if (isDirty() && !(await appConfirm("¿Descartar los cambios sin guardar de este perfil?", { confirmLabel: "Descartar" }))) return;
    show(profile);
  }

  function renderList() {
    listEl.innerHTML = "";
    if (!profiles.length) {
      listEl.innerHTML = '<p class="pe-empty">Todavía no hay perfiles.</p>';
    }
    profiles.forEach((profile) => {
      const item = document.createElement("button");
      item.type = "button";
      item.className = "pe-item";
      item.dataset.id = profile.id;
      const name = document.createElement("span");
      name.textContent = profile.name;
      const meta = document.createElement("small");
      const people = profile.member_count === 1 ? "1 persona" : `${profile.member_count || 0} personas`;
      meta.textContent = `${profile.accesses.length} accesos · ${people}`;
      item.append(name, meta);
      item.addEventListener("click", () => choose(profile));
      listEl.appendChild(item);
    });
  }

  toggleAll.addEventListener("click", () => {
    const free = editable();
    const check = !free.every((box) => box.checked);
    free.forEach((box) => (box.checked = check));
    refresh();
  });
  nameInput.addEventListener("input", refresh);
  discardBtn.addEventListener("click", () => show(selected));
  saveBtn.addEventListener("click", async () => {
    saveBtn.disabled = true;
    try {
      const saved = await save(selected, { name: nameInput.value.trim(), accesses: readAccessCheckboxes(accessesEl) });
      showMessage(`Perfil «${saved.name}» guardado.`, "success");
    } catch (err) {
      if (!err.isSessionExpired) showMessage(err.message);
      refresh();
    }
  });
  deleteBtn.addEventListener("click", async () => {
    const target = selected;
    if (!target || !(await appConfirm(`¿Borrar el perfil «${target.name}»?`))) return;
    try {
      await remove(target);
      showMessage(`Perfil «${target.name}» borrado.`, "success");
    } catch (err) {
      if (!err.isSessionExpired) showMessage(err.message);
    }
  });
  root.querySelector(".pe-create").addEventListener("submit", async (event) => {
    event.preventDefault();
    const input = event.target.querySelector("input");
    const name = input.value.trim();
    if (!name) return;
    try {
      const created = await save(null, { name, accesses: [] });
      input.value = "";
      showMessage(`Perfil «${created.name}» creado: elegí sus accesos.`, "success");
      const fresh = profiles.find((profile) => profile.id === created.id);
      if (fresh) show(fresh);
    } catch (err) {
      if (!err.isSessionExpired) showMessage(err.message);
    }
  });

  return {
    update(next) {
      profiles = next || [];
      const keepId = selected && selected.id;
      renderList();
      show(profiles.find((profile) => profile.id === keepId) || profiles[0] || null);
    },
    hasUnsavedChanges: isDirty,
  };
}

// ---------------------------------------------------------------------------
// Varios comercios por persona (apps/accounts/teams.py)
// ---------------------------------------------------------------------------

const TEAM_ROLE_LABELS = { owner: "Dueño", employee: "Empleado" };

// Selector del comercio actual (barra de arriba y panel). Cada pestaña
// trabaja en el suyo: al elegir otro, Auth.switchTeam lo guarda y recarga.
// La última opción lleva a crear un comercio o sumarse a otro. Sin
// comercios no dibuja nada.
function renderTeamSwitcher(container, user) {
  if (!container) return;
  container.replaceChildren();
  const teams = (user && Array.isArray(user.teams) && user.teams) || [];
  if (!teams.length) return;
  const current = user.team ? String(user.team.id) : "";

  const select = document.createElement("select");
  select.className = "team-switcher";
  select.setAttribute("aria-label", "Comercio en el que estás trabajando");
  select.title = "Comercio en el que estás trabajando";
  teams.forEach((team) => {
    const option = document.createElement("option");
    option.value = String(team.id);
    option.textContent = `${team.display_name || team.name || "Comercio"} · ${TEAM_ROLE_LABELS[team.role] || team.role}`;
    option.selected = String(team.id) === current;
    select.appendChild(option);
  });
  const other = document.createElement("option");
  other.value = "__start__";
  other.textContent = "Crear o sumarme a otro comercio…";
  select.appendChild(other);

  select.addEventListener("change", async () => {
    if (select.value === "__start__") {
      window.location.href = "comercio_inicio.html";
      return;
    }
    select.disabled = true;
    try {
      await window.Auth.switchTeam(select.value);
    } catch (err) {
      select.disabled = false;
      select.value = current;
      if (!err.isSessionExpired) showMessage(err.message);
    }
  });
  container.appendChild(select);
}

// Las invitaciones pendientes de la persona (/team/my-invitations/), con
// Aceptar/Rechazar. Aceptar SUMA un comercio (no saca de los otros) y la
// pestaña pasa a trabajar en él: onAccepted(data) decide qué sigue.
// La usan invitaciones.html y comercio_inicio.html.
function renderMyInvitations(list, { onAccepted, onChanged, emptyText = "No tenés invitaciones pendientes." } = {}) {
  const url = `${window.APP_CONFIG.API_BASE}/team/my-invitations/`;

  async function answer(invitation, decision) {
    if (decision === "accept") {
      const question =
        `¿Sumarte al comercio «${invitation.team_name}»?\n\n` +
        "Vas a trabajar sobre sus tiendas, pedidos y plantillas, con los accesos que te dieron. " +
        "Tus otros comercios siguen igual.";
      if (!await appConfirm(question, { confirmLabel: "Sumarme" })) return;
    }
    try {
      const response = await window.Auth.apiFetch(`${url}${invitation.id}/${decision}/`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
      });
      const data = await response.json().catch(() => ({}));
      if (!response.ok) throw new Error(getErrorMessage(data, "No se pudo responder la invitación."));
      if (decision === "accept") {
        if (data.user) window.Auth.saveSession(data.user);
        if (onAccepted) onAccepted(data);
        return;
      }
      showMessage(`Rechazaste la invitación de «${invitation.team_name}».`, "success");
      await load();
      if (onChanged) onChanged();
    } catch (err) {
      if (!err.isSessionExpired) showMessage(err.message);
    }
  }

  function render(invitations) {
    list.replaceChildren();
    if (!invitations.length) {
      const empty = document.createElement("li");
      empty.className = "access-muted";
      empty.textContent = emptyText;
      list.appendChild(empty);
      return;
    }
    invitations.forEach((invitation) => {
      const item = document.createElement("li");
      item.className = "team-item";
      const info = document.createElement("div");
      const name = document.createElement("strong");
      name.textContent = invitation.team_name;
      const who = document.createElement("div");
      who.className = "access-muted";
      who.textContent = `Te invitó ${invitation.invited_by || "el dueño"} · vence ${formatDate(invitation.expires_at)}`;
      const what = document.createElement("div");
      what.className = "access-muted";
      const names = invitation.access_labels || invitation.accesses || [];
      what.textContent = `${invitation.profile_name ? `Perfil «${invitation.profile_name}»: ` : ""}${names.join(", ") || "sin accesos"}`;
      info.append(name, who, what);
      const actions = document.createElement("div");
      actions.className = "team-actions";
      const accept = document.createElement("button");
      accept.type = "button";
      accept.className = "btn btn-primary btn-small";
      accept.textContent = "Aceptar";
      accept.addEventListener("click", () => answer(invitation, "accept"));
      const decline = document.createElement("button");
      decline.type = "button";
      decline.className = "btn btn-outline btn-small";
      decline.textContent = "Rechazar";
      decline.addEventListener("click", () => answer(invitation, "decline"));
      actions.append(accept, decline);
      item.append(info, actions);
      list.appendChild(item);
    });
  }

  async function load() {
    try {
      const response = await window.Auth.apiFetch(url);
      const data = await response.json().catch(() => []);
      if (!response.ok) throw new Error(getErrorMessage(data, "No se pudieron leer tus invitaciones."));
      render(data);
      return data;
    } catch (err) {
      if (!err.isSessionExpired) showMessage(err.message);
      return [];
    }
  }

  return { load };
}

// ---------------------------------------------------------------------------
// Mostrar / ocultar una contraseña: un botón con data-reveal="<id del input>"
// (las pantallas de acceso). Alterna el tipo del campo y el texto del botón.
// ---------------------------------------------------------------------------
document.addEventListener("click", (event) => {
  const button = event.target.closest("[data-reveal]");
  if (!button) return;
  const input = document.getElementById(button.dataset.reveal);
  if (!input) return;
  const show = input.type === "password";
  input.type = show ? "text" : "password";
  button.textContent = show ? "Ocultar" : "Ver";
  button.setAttribute("aria-pressed", String(show));
  input.focus();
});

// ---------------------------------------------------------------------------
// Deshacer (2026-11-02): en vez de "¿Seguro?", la acción se anuncia abajo con
// un botón "Deshacer" y recién se manda al servidor cuando pasan unos
// segundos. Cambiar el estado de un pedido avisa a la tienda y no vuelve
// atrás, así que lo único honesto es no mandarlo hasta que vence el aviso.
//   const done = await appUndoable("Pedido #501: despachado", () => ship(), { seconds: 5 });
// Devuelve lo que devuelve la acción, o false si se deshizo. Si se cierra la
// página con algo pendiente, el navegador pregunta antes de salir.
// ---------------------------------------------------------------------------
const appUndoPending = new Set();

window.addEventListener("beforeunload", (event) => {
  if (!appUndoPending.size) return;
  event.preventDefault();
  event.returnValue = "";
});

function appUndoStack() {
  let stack = document.getElementById("appUndoStack");
  if (!stack) {
    stack = document.createElement("div");
    stack.id = "appUndoStack";
    stack.className = "app-undo-stack";
    stack.setAttribute("role", "status");
    stack.setAttribute("aria-live", "polite");
    document.body.appendChild(stack);
  }
  return stack;
}

function appUndoable(message, action, { seconds = 6, undoLabel = "Deshacer" } = {}) {
  return new Promise((resolve, reject) => {
    const toast = document.createElement("div");
    toast.className = "app-undo";
    toast.style.setProperty("--undo-seconds", `${seconds}s`);
    const text = document.createElement("span");
    text.className = "app-undo-text";
    text.textContent = message;
    const button = document.createElement("button");
    button.type = "button";
    button.className = "app-undo-btn";
    button.textContent = undoLabel;
    const bar = document.createElement("span");
    bar.className = "app-undo-bar";
    toast.append(text, button, bar);
    appUndoStack().appendChild(toast);

    const pending = {};
    appUndoPending.add(pending);
    const finish = () => {
      appUndoPending.delete(pending);
      toast.remove();
    };
    const timer = setTimeout(async () => {
      finish();
      try {
        resolve(await action());
      } catch (err) {
        reject(err);
      }
    }, seconds * 1000);
    button.addEventListener("click", () => {
      clearTimeout(timer);
      finish();
      resolve(false);
    });
  });
}

// ---------------------------------------------------------------------------
// Índice de funciones del usuario: lo usan el buscador del panel
// (dashboard.js, setupToolSearch) y el de la barra superior
// (command_palette.js, Ctrl+K). ``sections`` y ``menu`` vienen de
// GET /auth/users/me/dashboard/, ya filtrados por permiso.
// ---------------------------------------------------------------------------
function normalizeSearch(text) {
  return String(text || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

// Funciones que no son una página sino un botón dentro de otra (Mis pedidos,
// Mi cuenta, Ayuda): sin esto, buscar "planilla" no encontraba la planilla de
// retiro. Cada una solo aparece con su permiso; si se renombra el botón,
// cambiar el texto acá también.
const IN_PAGE_TOOLS = [
  { label: "Despachar pedidos", url: "pedidos.html", section: "Pedidos", perm: "orders.dispatch" },
  { label: "Escanear para despachar (cámara o pistola lectora)", url: "escanear.html", section: "Pedidos", perm: "orders.dispatch" },
  { label: "Planilla de retiro (elegí pedidos en Mis pedidos)", url: "pedidos.html", section: "Pedidos", perm: "orders.manifest" },
  { label: "Cargar seguimientos desde planilla", url: "pedidos.html", section: "Pedidos", perm: "orders.tracking_import" },
  { label: "Corregir el estado de un pedido marcado por error (menú ⋯ del pedido)", url: "pedidos.html", section: "Pedidos", perm: "orders.dispatch" },
  { label: "Nuevo pedido a mano", url: "pedidos.html#nuevo", section: "Pedidos", perm: "orders.create_manual" },
  { label: "Mis direcciones", url: "direcciones.html", section: "Pedidos", perm: "addresses.manage" },
  { label: "Cambiar mi contraseña", url: "organizacion.html#perfil", section: "Mi cuenta", perm: null },
  { label: "Seguridad de la cuenta", url: "seguridad.html", section: "Mi cuenta", perm: null },
  { label: "Sesiones abiertas (cerrar sesión en otros dispositivos)", url: "seguridad.html#sesiones", section: "Mi cuenta", perm: null },
  { label: "Datos del comercio", url: "equipo.html#datos", section: "Mi comercio", perm: null },
  { label: "Estadísticas del comercio", url: "estadisticas.html", section: "Estadísticas", perm: "stats.dispatch" },
  { label: "Crear o sumarme a otro comercio", url: "comercio_inicio.html", section: "Mi cuenta", perm: null },
  { label: "Código para sumarse al comercio", url: "equipo.html#miembros", section: "Mi comercio", perm: "team.manage" },
  { label: "Salir de este comercio", url: "equipo.html#datos", section: "Mi comercio", perm: null },
  { label: "Dar de baja el comercio", url: "equipo.html#datos", section: "Mi comercio", perm: "team.manage" },
  { label: "Preguntas frecuentes", url: "ayuda.html#preguntas", section: "Ayuda", perm: null },
];

function collectTools(sections, menu, sidebar = []) {
  const tools = [];
  const seen = new Map();
  const sectionOf = {};
  // Una página aparece una sola vez: si el menú la llama distinto que la
  // tarjeta ("Exportar" / "Exportar pedidos"), el otro nombre también sirve
  // para encontrarla. Las funciones dentro de una página (IN_PAGE_TOOLS)
  // comparten la URL a propósito: esas van por nombre.
  // ``hint``: qué hace la función (FUNCTION_HINTS en el backend); se muestra
  // en el resultado y también se busca en ella ("dónde despacho").
  const add = (label, url, section, { byName = false, hint = "" } = {}) => {
    if (!label || !url) return;
    const key = byName ? `${normalizeSearch(label)}|${url}` : url;
    const existing = seen.get(key);
    if (existing) {
      existing.haystack += ` ${normalizeSearch(label)}`;
      if (hint && !existing.hint) {
        existing.hint = hint;
        existing.haystack += ` ${normalizeSearch(hint)}`;
      }
      return;
    }
    const tool = { label, url, section: section || "", hint, haystack: normalizeSearch(`${label} ${section || ""} ${hint}`) };
    seen.set(key, tool);
    tools.push(tool);
  };
  sections.forEach((section) => {
    sectionOf[section.url] = section.label;
    add(section.label, section.url, "Sección");
    (section.links || []).forEach((link) => {
      sectionOf[link.url] = section.label;
      add(link.label, link.url, section.label, { hint: link.hint || "" });
    });
  });
  // Las funciones de la barra lateral (las que hoy se usan para navegar),
  // con su descripción: así "despachado" encuentra también Escanear.
  sidebar
    .filter((item) => !item.disabled)
    .forEach((item) => {
      add(item.label, item.url, "Sección");
      (item.links || []).forEach((link) => add(link.label, link.url, item.label, { hint: link.hint || "" }));
    });
  menu
    .filter((item) => item.enabled !== false)
    .forEach((item) => add(item.label, item.url, sectionOf[item.url] || "Otras"));
  IN_PAGE_TOOLS.filter((tool) => !tool.perm || sessionHasPermission(tool.perm)).forEach((tool) =>
    add(tool.label, tool.url, tool.section, { byName: true }),
  );
  return tools;
}


// ---------------------------------------------------------------------------
// Pedidos de ejemplo (GET/POST/DELETE /orders/sample/): un comercio nuevo
// prueba imprimir sin conectar su tienda. El aviso "Estás viendo pedidos de
// ejemplo · Borrarlos" sale en el panel y en Mis pedidos mientras haya.
// ---------------------------------------------------------------------------
const SAMPLE_ORDERS_URL = `${window.APP_CONFIG.API_BASE}/orders/sample/`;

async function createSampleOrders() {
  const response = await window.Auth.apiFetch(SAMPLE_ORDERS_URL, { method: "POST" });
  const data = await response.json().catch(() => ({}));
  if (!response.ok) throw new Error(getErrorMessage(data, "No se pudieron cargar los pedidos de ejemplo."));
  return data.count;
}

async function renderSampleOrdersNotice(container, { onChange } = {}) {
  if (!container) return;
  container.hidden = true;
  let count = 0;
  try {
    const response = await window.Auth.apiFetch(SAMPLE_ORDERS_URL);
    if (!response.ok) return;
    count = (await response.json()).count || 0;
  } catch (err) {
    return;
  }
  if (!count) return;
  container.innerHTML = "";
  const icon = document.createElement("i");
  icon.className = "ph ph-flask";
  icon.setAttribute("aria-hidden", "true");
  const text = document.createElement("span");
  text.textContent = `Estás viendo ${count === 1 ? "1 pedido de ejemplo" : `${count} pedidos de ejemplo`}: probá imprimir sus rótulos sin miedo. Cuando conectes tu tienda, borralos.`;
  container.append(icon, text);
  if (sessionHasPermission("orders.create_manual")) {
    const button = document.createElement("button");
    button.type = "button";
    button.className = "btn btn-outline btn-small";
    button.textContent = "Borrar los ejemplos";
    button.addEventListener("click", async () => {
      if (!(await appConfirm("¿Borrar los pedidos de ejemplo? Tus pedidos reales no se tocan."))) return;
      button.disabled = true;
      try {
        const response = await window.Auth.apiFetch(SAMPLE_ORDERS_URL, { method: "DELETE" });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) throw new Error(getErrorMessage(data, "No se pudieron borrar."));
        const kept = data.kept
          ? ` ${data.kept === 1 ? "Quedó 1, que ya tiene un envío creado con un transportista" : `Quedaron ${data.kept}, que ya tienen un envío creado con un transportista`}: cancelá ese envío y volvé a probar.`
          : "";
        showMessage(`Listo, se borraron los pedidos de ejemplo.${kept}`, kept ? "warning" : "success");
        container.hidden = true;
        if (onChange) onChange();
      } catch (err) {
        if (err.isSessionExpired) return;
        showMessage(err.message);
        button.disabled = false;
      }
    });
    container.appendChild(button);
  }
  container.hidden = false;
}

// ---- Después de entrar ---------------------------------------------------
// A dónde va alguien que acaba de entrar (login, Google, verificar_ingreso).
// Primero lo que quedó a medio hacer (instalar la app, imprimir desde
// Tiendanube, sumarse a un comercio); después ?next=, la página que pidió sin
// sesión, solo si es una página de esta misma carpeta (un ?next= con otro
// sitio no puede usarse para mandar a alguien afuera tras el login).
function authLandingPage(user, search = window.location.search) {
  if (user && user.must_change_password) return "cambiar-password.html";
  // Sin confirmar el email no puede usar la app: primero eso.
  if (user && user.email_verified === false) return "confirmar_email.html";
  if (localStorage.getItem("pendingTiendanubePrint")) {
    return localStorage.getItem("pendingTiendanubePage") || "imprimir_tiendanube.html";
  }
  if (localStorage.getItem("pendingStoreClaim")) return "tiendas.html";
  if (localStorage.getItem("pendingJoinCode")) {
    return "unirse.html?code=" + encodeURIComponent(localStorage.getItem("pendingJoinCode"));
  }
  const next = new URLSearchParams(search || "").get("next") || "";
  if (/^[a-z0-9_-]+\.html(#[a-z0-9_-]*)?$/i.test(next) && !/^(index|register|logoutpage)\.html/i.test(next)) {
    return next;
  }
  const role = String((user && user.role) || "").toLowerCase();
  const isAdmin = Boolean((user && user.is_staff) || role === "admin");
  return isAdmin ? "gestionuser.html" : "dashboard.html";
}

// La cuenta tiene la verificación en dos pasos: el login no entregó la sesión
// sino un desafío. Se guarda en ESTA pestaña (nunca en la URL) y se sigue en
// verificar_ingreso.html. Devuelve true si había desafío.
function startMfaChallenge(data, remember) {
  if (!data || !data.mfa_required) return false;
  try {
    sessionStorage.setItem(
      "mfaChallenge",
      JSON.stringify({
        mfa_token: data.mfa_token,
        method: data.method,
        email_hint: data.email_hint || "",
        remember: remember ?? null,
        search: window.location.search,
      })
    );
  } catch {
    // Sin sessionStorage no hay cómo seguir: la página del código lo dice.
  }
  window.location.replace("verificar_ingreso.html");
  return true;
}

// Copia un texto al portapapeles y avisa en #pageMessage (o pide copiarlo a
// mano si el navegador no deja, por ejemplo en http sin localhost).
async function copyText(text, successMessage = "Copiado.") {
  try {
    await navigator.clipboard.writeText(text);
    showMessage(successMessage, "success");
    return true;
  } catch {
    await appPrompt("Copialo desde acá:", text);
    return false;
  }
}

// ---- Contraseñas: medidor y aviso de Mayúsculas -----------------------------
// Las reglas son las del backend (validate_password_strength): 8 caracteres,
// una mayúscula y un número. El medidor solo adelanta lo que el servidor va a
// decir; "fuerte" suma 12+ caracteres o un símbolo. Se engancha solo a todo
// <input data-password-meter>; el aviso de Mayúsculas, a toda contraseña.
const PASSWORD_RULES = [
  { label: "8 caracteres", test: (value) => value.length >= 8 },
  { label: "una mayúscula", test: (value) => /[A-ZÁÉÍÓÚÑ]/.test(value) },
  { label: "un número", test: (value) => /\d/.test(value) },
];

function passwordStrength(value) {
  const met = PASSWORD_RULES.filter((rule) => rule.test(value)).length;
  if (!value) return { level: 0, label: "" };
  if (met < PASSWORD_RULES.length) return { level: 1, label: "Débil" };
  if (value.length >= 12 || /[^A-Za-z0-9ÁÉÍÓÚÑáéíóúñ]/.test(value)) return { level: 3, label: "Fuerte" };
  return { level: 2, label: "Aceptable" };
}

function attachPasswordMeter(input, container) {
  if (!input || input.dataset.meterReady) return;
  input.dataset.meterReady = "1";
  const box = container || document.createElement("div");
  box.className = "password-meter";
  box.setAttribute("aria-live", "polite");
  box.innerHTML = '<div class="password-meter-bar"><span></span><span></span><span></span></div>' +
    '<span class="password-meter-label"></span><ul class="password-meter-rules"></ul>';
  if (!container) (input.closest(".access-input") || input).insertAdjacentElement("afterend", box);
  const list = box.querySelector(".password-meter-rules");
  PASSWORD_RULES.forEach((rule) => {
    const li = document.createElement("li");
    li.textContent = rule.label;
    list.append(li);
  });
  const update = () => {
    const value = input.value;
    const strength = passwordStrength(value);
    box.dataset.level = String(strength.level);
    box.querySelector(".password-meter-label").textContent = strength.label;
    [...list.children].forEach((li, index) => li.classList.toggle("is-met", PASSWORD_RULES[index].test(value)));
    box.hidden = !value;
  };
  input.addEventListener("input", update);
  update();
}

function attachCapsLockWarning(input) {
  if (!input || input.dataset.capsReady) return;
  input.dataset.capsReady = "1";
  const note = document.createElement("small");
  note.className = "caps-warning";
  note.textContent = "Tenés las mayúsculas activadas.";
  note.hidden = true;
  note.setAttribute("role", "status");
  (input.closest(".access-input") || input).insertAdjacentElement("afterend", note);
  const check = (event) => {
    if (typeof event.getModifierState === "function") note.hidden = !event.getModifierState("CapsLock");
  };
  input.addEventListener("keydown", check);
  input.addEventListener("keyup", check);
  input.addEventListener("blur", () => (note.hidden = true));
}

function attachPasswordHelpers(root = document) {
  root.querySelectorAll("input[data-password-meter]").forEach((input) => attachPasswordMeter(input));
  root.querySelectorAll('input[type="password"]').forEach((input) => attachCapsLockWarning(input));
}

if (document.readyState === "loading") {
  document.addEventListener("DOMContentLoaded", () => attachPasswordHelpers());
} else {
  attachPasswordHelpers();
}
