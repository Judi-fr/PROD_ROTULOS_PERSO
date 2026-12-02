# QA de integraciones de tiendas y transportistas — 2 de diciembre de 2026

Pedido del equipo: saber, plataforma por plataforma, qué funciona de punta a punta antes de seguir con
clientes. Rama `claude/qa-integraciones-3dd5e9` (sale de `main` en `83c4f36`).

**Resultado corto:** no apareció ninguna falla en el código de la app. Todo lo que se pudo recorrer
anduvo: los pedidos entran, se ven en Mis pedidos filtrando por tienda, se imprimen, se despachan con
los tres transportistas y el despacho vuelve a la tienda en las plataformas que lo admiten. Lo que **no**
se pudo probar contra una tienda real (Tiendanube, Shopify, VTEX, Magento) se probó con los dobles de los
tests; esa diferencia está marcada en cada celda.

## Cómo se probó

| Nivel | Qué es |
|---|---|
| **Vivo** | Backend, worker y API corriendo de verdad (puerto propio 8010, base SQLite aparte, mails a la consola), llamados por HTTP como el frontend. Tienda WooCommerce local real (podman `woo-wp`, por Tailscale Funnel). Andreani y Correo con sus servidores simulados (`fake_andreani_server`, `fake_correo_server`); **OCA contra su QA público real**. Mis pedidos se abrió en el navegador. |
| **Simulado** | Test nuevo `apps/integrations/tests/test_platforms_end_to_end.py`: el recorrido completo por la API con los dobles de cada plataforma (`FakeTiendanubeApi`, `FakeShopify`, `FakeVtex`, `FakeMagento`) y el Andreani simulado. |
| **Suites** | `apps.integrations`, `apps.carriers` y `apps.orders.tests.test_commercial_flow`: **598 tests, OK** (594 existentes + 4 nuevos). |

Producción (`https://rotulos.human-log.org`, solo la URL pública): `GET /api/v1/health/system/` → todo
`ok` (database, worker, integration_queue, label_batches, disk, alert_mail, monitor, stores, carriers);
`health/ready/` → 200.

## Tabla plataforma × acción

✅ funciona · ❌ falla · ⚪ no se pudo probar · — no existe en esa plataforma (por diseño)

| Acción | Tiendanube | Shopify | WooCommerce | VTEX | Magento | Empretienda |
|---|---|---|---|---|---|---|
| Conectar la tienda | ✅ simulado¹ | ✅ simulado¹ | ✅ **vivo** (claves pegadas a mano) | ✅ simulado (`connect-manual`) | ✅ simulado (`connect-manual`) | ✅ **vivo** (`seed_demo`) + flujo comercial |
| Pedidos entran a la app | ✅ simulado (importación inicial)² | ✅ simulado | ✅ **vivo** (importación inicial)³ | ✅ simulado (setup + hook/feed) | ✅ simulado (repaso) | ✅ **vivo** (planilla) |
| Se ven en Mis pedidos filtrando por la tienda | ✅ simulado (`?store=`) | ✅ simulado | ✅ **vivo** (API y pantalla `pedidos.html?tienda=`) | ✅ simulado | ✅ simulado | ✅ **vivo** |
| Imprimir rótulo (`labels/batch`) | ✅ simulado | ✅ simulado | ✅ **vivo** | ✅ simulado | ✅ simulado | ✅ **vivo** |
| Despachar: cotizar / crear / rótulo + etiqueta / seguimiento / cancelar | ✅ simulado (Andreani) | ✅ simulado (Andreani) | ✅ **vivo** (Andreani) | ✅ simulado (Andreani) | ✅ simulado (Andreani) | ✅ **vivo** (Andreani, Correo y OCA) |
| El despacho y el seguimiento vuelven a la tienda | ✅ simulado (fulfillment order `DISPATCHED` + tracking) | ✅ simulado (`fulfillmentCreate` con tracking y "Andreani") | ✅ **vivo** (pedido → Completado + nota al cliente con número y link) | ✅ simulado (tracking en la factura; sin factura espera) | ✅ simulado (shipment + track) | — (no tiene API) |
| Admin de la tienda: rótulos | ✅ simulado (`print-link`) | ✅ simulado (`print-link` con ID token) | ✅ **vivo**⁴ (pedido firmado como el plugin) | — (haría falta app VTEX IO) | ✅ simulado (pedido firmado como el módulo) | — |
| Admin de la tienda: planilla de retiro | ✅ simulado | ✅ simulado | ✅ **vivo**⁴ | — | ✅ simulado | — |
| Admin de la tienda: despachar | ✅ simulado | ✅ simulado | ✅ **vivo**⁴ ⁵ | — | ✅ simulado | — |
| Precio en el checkout | ✅ suites | — | ✅ **vivo** (endpoint `rates`)⁴ | ✅ suites (tabla publicada) | ✅ suites | — |
| Con una tienda real de la plataforma | ⚪ no hay tienda conectada en local | ⚪ ídem | ✅ tienda local | ⚪ sin cuenta | ⚪ sin tienda | ✅ (no llama a nada) |

¹ La conexión OAuth (instalación, callback, reclamo) está en las suites de cada plataforma; el recorrido
nuevo arranca con la tienda ya conectada.
² El problema visto en producción el 30/11 (tiendas Tiendanube conectadas sin pedidos) **ya está cubierto
por la otra sesión** (repaso periódico + "Traer pedidos ahora", sin commitear en `marco2`); no está en esta
rama y acá no se reprodujo porque no hay tienda Tiendanube real en local.
³ Entraron los 2 pedidos de los últimos 30 días; 3 pedidos de octubre (uno todavía "Procesando") no
entraron. Es lo esperado (`INTEGRATIONS_INITIAL_IMPORT_DAYS` = 30), pero conviene avisarle al comercio
que lo pendiente de antes no se trae solo.
⁴ El contenedor de WordPress no llega al backend de QA (escucha en 127.0.0.1), así que el pedido del
plugin se armó desde afuera con la misma firma que el PHP (`X-Rotulos-Signature`, HMAC-SHA256 del cuerpo
con el secreto que "Verificar plugin" dejó en la tienda). "Verificar plugin" **sí** corrió de verdad
contra la tienda y escribió URL, número de tienda y secreto. Lo que no se ejecutó es el PHP dentro del
admin de WordPress ni el método de envío en el checkout de WordPress.
⁵ Con los tres transportistas listos responde 400 "Tenés varios transportistas conectados: elegí con cuál
se despacha desde esta tienda…": es el comportamiento acordado. Eligiendo Andreani en la tienda
(`dispatch_carrier`) creó el envío y devolvió el PDF.

## Transportistas (en vivo, sobre pedidos de Empretienda y WooCommerce)

| Acción | Andreani (simulado por HTTP) | Correo Argentino (simulado por HTTP) | OCA (**QA público real**) |
|---|---|---|---|
| Guardar cuenta + "Probar conexión" | ✅ | ✅ (Paq.ar + MiCorreo) | ✅ (1174 operativas)⁶ |
| Cotizar | ✅ $968,00 | ✅ $498,06 | ✅ $13,45 (tarifa de QA) |
| Crear envío | ✅ | ✅ | ✅ número de 19 dígitos |
| Imprimir rótulo + etiqueta (un PDF) | ✅ | ✅ | ✅ |
| Actualizar seguimiento | ✅ (admitido → en camino → entregado; el pedido lo sigue) | ✅ | ✅ |
| Cancelar envío | ✅ | ✅ | ✅ |

Andreani y Correo siguen sin credenciales reales: lo marcado "A CONFIRMAR" en `CLAUDE.md` sigue igual.

⁶ Con la cuenta de prueba de OCA, "Probar conexión" carga las 1174 operativas en la lista. Si se guardan
todas, la cuenta queda "no lista" porque algunas salen desde sucursal y piden la sucursal de origen. La
pantalla ya dice "quitá las que no uses y guardá", y un comercio real tiene pocas; no es una falla, pero es
el primer tropiezo probable en una prueba con OCA.

## Fallas encontradas

**En la app: ninguna.** Ningún 500 ni error en los logs del API ni del worker durante las pruebas en vivo.

En los tests (no afecta a la app, queda documentado en el test nuevo):

- **Los dobles de Andreani y de Tiendanube, VTEX y Magento parchean el mismo `requests.request` global**
  (`patch("apps.carriers.andreani.client.requests.request")` y
  `patch("apps.integrations.providers.vtex.provider.requests.request")` apuntan al mismo objeto del
  paquete `requests`): en un test que usa los dos, gana el último y Andreani recibe las llamadas de la
  tienda (`AttributeError: 'NoneType' object has no attribute 'group'` al cotizar, 500 al conectar VTEX o
  Magento). Shopify no choca porque usa `requests.post`. El test nuevo reparte por URL
  (`PlatformFlow.route_requests`). Si alguien combina esos dobles en otro test, le va a pasar lo mismo.
- `magento_order()` trae por defecto `created_at` 2026-10-01: ya quedó fuera de la ventana de 30 días de la
  importación inicial; el test nuevo usa la fecha de hoy (el test de importación de Magento ya lo hacía).

## Lo que no se pudo probar, y por qué

- **Tiendanube y Shopify reales**: no hay ninguna tienda de esas plataformas conectada en la base local
  (solo la de Empretienda del demo) y no se crearon cuentas. Tampoco se tocó producción.
- **VTEX y Magento reales**: no hay cuenta ni tienda (ya era así; ver "A CONFIRMAR" en `CLAUDE.md`).
- **El PHP del plugin de WooCommerce dentro de WordPress** (acción masiva en el admin y método de envío del
  checkout) y el **módulo de Magento**: ver nota ⁴; Magento además sigue sin haber corrido nunca en una
  tienda.
- **La extensión de impresión de Shopify** dentro del admin de Shopify y **los links de Tiendanube** en su
  Partner Portal: necesitan la tienda real.
- **Webhooks de WooCommerce en vivo**: el backend de QA no tenía `INTEGRATIONS_PUBLIC_BASE_URL` propia (el
  túnel apunta al backend de desarrollo en el puerto 8000), así que la tienda quedó con el aviso "No se
  registraron los webhooks" y los pedidos entraron por la importación inicial. Los webhooks están en las
  suites.

## Cambios en el entorno local de prueba

- Tienda WooCommerce local: se prendieron los contenedores `woo-db`/`woo-wp`, se actualizó el plugin
  "Rótulos de envío" de **1.1.0 a 1.4.0** (la del repo), se crearon 2 pedidos de prueba (#17, #18, ahora
  Completados por el despacho) y "Verificar plugin" dejó en sus ajustes la URL del túnel
  (`…ts.net/api/v1/integrations/woocommerce/…`) con el número de tienda 2 de la base de QA: al conectarla
  desde la base de desarrollo, "Verificar plugin" la vuelve a escribir. La clave REST creada para la prueba
  se borró al terminar.
- Ni la base de desarrollo (`backend/db.sqlite3` del checkout principal) ni sus servidores (8000/8001) se
  tocaron.

## Archivos

- `backend/apps/integrations/tests/test_platforms_end_to_end.py` — el recorrido completo por plataforma
  (Tiendanube, Shopify, VTEX, Magento): pedidos por tienda, lote de rótulos, despacho Andreani con
  cotización, rótulo + etiqueta, seguimiento y cancelación, despacho de vuelta en la tienda y las tres
  acciones del admin donde existen. Correrlo: `python manage.py test apps.integrations.tests.test_platforms_end_to_end`.
