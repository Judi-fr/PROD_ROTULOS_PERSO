"""El panel agrupado (2026-10-20, pedido del usuario: "hay muchos botones y
se terminó creando un menú larguísimo").

En vez de un botón por pantalla, seis secciones (siete para el admin). Cada
una abre su pantalla principal y lleva adentro, como links, las funciones
secundarias que esa pantalla también muestra arriba. Una sección o un link
aparece solo si la persona tiene el permiso (que ya cruza rol y accesos del
equipo, ver ``permissions_map.user_has_permission``). El ``menu`` plano de
``DashboardView`` se sigue mandando para lo que todavía lo lea.

``onboarding``: los primeros pasos de un comercio nuevo, solo para el dueño.
"""

from __future__ import annotations

from .permissions_map import _role_has_permission, get_effective_role, user_has_permission


# Qué hace cada función cuyo nombre no lo dice solo (2026-12-02, lista aprobada
# por el usuario: "una breve descripción de qué hace cada función rara"). Por
# URL: la barra lo muestra al pasar el mouse y la búsqueda (Ctrl+K) lo muestra
# y busca en él. Una función nueva con nombre poco claro suma su línea acá.
FUNCTION_HINTS = {
    "documentos.html": "Los rótulos que ya generaste, para descargarlos de nuevo.",
    "cola_impresion.html": "Lo que se está mandando a tus impresoras.",
    "escanear.html": "Leé el código del rótulo para marcar el pedido como despachado.",
    "estado_pedidos.html": "Pasá muchos pedidos juntos a despachado o cancelado.",
    "despachar.html": "Despachá con un transportista que no está conectado, con el seguimiento a mano.",
    "rotulos_tienda.html": "Los rótulos que Tiendanube te pidió desde su panel.",
    "tarifas_envio.html": "Tus precios de envío por código postal y peso.",
    "checkout_transportistas.html": "Que tus compradores vean el precio del transportista al comprar.",
    "importar_rotulo.html": "Copiá el diseño de un rótulo que ya tenés en papel.",
    "equipo.html#miembros": "Quién trabaja en tu comercio y qué puede hacer cada persona.",
}



# La guía de cada sección (2026-12-10, opción B del boceto aprobada por el
# usuario): un recuadro arriba de la página con todas las funciones de la
# sección, qué hace cada una y un botón para ir, que se oculta con "Ya lo
# entendí". A diferencia de FUNCTION_HINTS, acá van TODAS las funciones (la
# guía las muestra todas, también las de nombre claro). Por URL; una función
# nueva de la barra suma su línea acá.
GUIDE_TEXTS = {
    "pedidos.html": "Todos tus pedidos: despachá, imprimí y seguí cada uno.",
    "escanear.html": "Leé el código del rótulo con la cámara para encontrar o despachar el pedido.",
    "importar.html": "Cargá muchos pedidos de una vez desde una planilla.",
    "estado_pedidos.html": "Pasá muchos pedidos juntos a despachado o cancelado.",
    "despachar.html": "Despachá con un transportista que no está conectado, con el seguimiento a mano.",
    "exportar_pedidos.html": "Bajá tus pedidos en una planilla de Excel o CSV.",
    "imprimir_rotulos.html": "Elegí pedidos y sacá sus rótulos en PDF o en tu impresora.",
    "documentos.html": "Los rótulos que ya generaste, para descargarlos de nuevo.",
    "cola_impresion.html": "Lo que se está mandando a tus impresoras.",
    "impresoras.html": "Conectá tus impresoras para imprimir sin descargar archivos.",
    "mis_plantillas.html": "Los diseños que ya armaste. Al imprimir elegís uno.",
    "galeria_plantillas.html": "Empezá un diseño desde la galería o en blanco.",
    "importar_rotulo.html": "Sacale una foto a un rótulo de papel y lo copiamos.",
    "tiendas.html": "Tus tiendas conectadas y cómo salen sus rótulos.",
    "rotulos_tienda.html": "Los rótulos que Tiendanube te pidió desde su panel.",
    "tarifas_envio.html": "Tus precios de envío por código postal y peso.",
    "checkout_transportistas.html": "Que tus compradores vean el precio del transportista al comprar.",
    "equipo.html#datos": "Nombre, CUIT, remitente y logo de tu comercio.",
    "equipo.html#miembros": "Quién trabaja en tu comercio y qué puede hacer cada persona.",
    "equipo.html#actividad": "Qué hizo cada persona del equipo y cuándo.",
    "ayuda.html#preguntas": "Las dudas más comunes, respondidas.",
    "ayuda.html#nuevo-mensaje": "Escribinos y te respondemos por acá y por mail.",
    "notificaciones.html": "Lo que se rompió en tu comercio y necesita que lo mires.",
}

# Qué es cada sección, en una línea (el título de la guía).
SECTION_DESCRIPTIONS = {
    "orders": "Lo que entra de tus tiendas y lo que cargás a mano.",
    "print": "Los rótulos de tus pedidos, en papel o en tu impresora.",
    "design": "Cómo se ve el rótulo que pegás en cada paquete.",
    "stores": "Las tiendas de donde llegan tus pedidos.",
    "carriers": "Las empresas con las que despachás y lo que cobrás por el envío.",
    "business": "Los datos de tu comercio y las personas que trabajan en él.",
    "help": "Dudas, soporte y avisos.",
}


def _links(user, candidates):
    links = []
    for label, url, permission in candidates:
        if permission is not None and not user_has_permission(user, permission):
            continue
        link = {"label": label, "url": url}
        if url in FUNCTION_HINTS:
            link["hint"] = FUNCTION_HINTS[url]
        if url in GUIDE_TEXTS:
            link["guide"] = GUIDE_TEXTS[url]
        elif url.startswith("transportista.html?carrier="):
            link["guide"] = f"Conectá tu cuenta de {label} para cotizar, despachar e imprimir su etiqueta."
        links.append(link)
    return links


def build_sections(user):
    can = lambda permission: user_has_permission(user, permission)  # noqa: E731
    sections = []

    def add(key, label, icon, url, description, links):
        sections.append(
            {"key": key, "label": label, "icon": icon, "url": url, "description": description, "links": _links(user, links)}
        )

    if can("orders.view"):
        add(
            "orders", "Pedidos", "mdi mdi-package-variant", "pedidos.html",
            "Despachar, imprimir y seguir tus pedidos.",
            [
                ("Importar planilla", "importar.html", "orders.import"),
                ("Exportar", "exportar_pedidos.html", "orders.export"),
                ("Cambiar estado", "estado_pedidos.html", "orders.dispatch"),
            ],
        )
    if can("labels.batch") or can("documents.view"):
        add(
            "print", "Imprimir", "mdi mdi-printer",
            "imprimir_rotulos.html" if can("labels.batch") else "documentos.html",
            "Rótulos de muchos pedidos de una vez.",
            [
                ("Documentos", "documentos.html", "documents.view"),
                ("Cola de impresión", "cola_impresion.html", "labels.batch"),
                ("Impresoras", "impresoras.html", "printers.manage"),
            ],
        )
    if can("labels.view"):
        add(
            "design", "Diseño de rótulos", "mdi mdi-view-grid-plus-outline", "mis_plantillas.html",
            "Tus plantillas y cómo sale cada rótulo.",
            [
                # Lo principal es la plantilla: es con lo que se imprimen los pedidos.
                ("Nueva plantilla", "galeria_plantillas.html", "labels.template_create"),
                ("Desde una foto", "importar_rotulo.html", "processing.import"),
            ],
        )
    if can("stores.manage") or can("carriers.manage"):
        add(
            "stores", "Tiendas y envíos", "mdi mdi-store-outline",
            "tiendas.html" if can("stores.manage") else "tarifas_envio.html",
            "Tus tiendas, tarifas y transportistas en el checkout.",
            [
                ("Tarifas", "tarifas_envio.html", "carriers.manage"),
                ("Precio en el checkout", "checkout_transportistas.html", "carriers.manage"),
                ("Rótulos pedidos por la tienda", "rotulos_tienda.html", "orders.view"),
            ],
        )
    # Mi comercio (antes "Mi cuenta" con el equipo, 2026-10-30): los datos del
    # comercio, el equipo y las estadísticas, en pestañas de equipo.html. Mi
    # cuenta (organizacion.html) queda solo para la persona, en el menú de su
    # foto. Cada herramienta aparece con su permiso; alcanza uno de ellos.
    business_links = [
        ("Estadísticas", "estadisticas.html", ("stats.dispatch", "stats.carriers", "stats.buyers")),
        ("Miembros y perfiles", "equipo.html#miembros", ("team.manage",)),
        ("Actividad", "equipo.html#actividad", ("team.manage",)),
    ]
    business_links = [(label, url, None) for label, url, perms in business_links if any(can(key) for key in perms)]
    if not business_links:
        business_links = [
            ("Datos del comercio", "equipo.html#datos", None),
            ("Tu cuenta", "organizacion.html", None),
            ("Tu actividad", "mi_actividad.html", "users.me.view"),
        ]
    add(
        "business", "Mi comercio", "mdi mdi-account-group-outline", "equipo.html",
        "Los datos de tu comercio, tu equipo y cómo le va.",
        business_links,
    )
    add(
        "help", "Ayuda", "mdi mdi-lifebuoy", "ayuda.html", "Preguntas frecuentes, consultas a soporte y avisos.",
        [
            ("Preguntas frecuentes", "ayuda.html#preguntas", None),
            ("Escribir a soporte", "ayuda.html#nuevo-mensaje", "support.create"),
            ("Avisos", "notificaciones.html", None),
        ],
    )
    if get_effective_role(user) == "admin":
        add(
            "admin", "Administración", "mdi mdi-shield-account-outline", "gestionuser.html",
            "Usuarios, roles, auditoría, soporte y estado del sistema.",
            [
                ("Registros de auditoría", "auditoria.html", "audit.view"),
                ("Soporte", "soporte_admin.html", "support.view_all"),
                ("Estado del sistema", "estado_sistema.html", "monitoring.view"),
            ],
        )
    return sections


# Las secciones que son trabajo de un comercio: sin uno elegido van en gris.
MERCHANT_SECTIONS = ("orders", "print", "design", "stats", "stores", "carriers")


def build_sidebar(user):
    """La barra lateral del comerciante (2026-11-18, boceto aprobado por el
    usuario): la misma en todas sus páginas, en vez de las tarjetas del panel.

    Cada ítem: ``key``, ``label``, ``icon`` (nombre de Phosphor), ``url`` (su
    pantalla principal), ``links`` (las funciones secundarias, que se
    despliegan cuando la sección está activa), ``match`` (otras páginas que
    pertenecen a la sección, para marcarla activa), ``badge`` (qué número del
    resumen de pedidos lleva: ``orders``/``print`` o ``None``) y ``place``
    (``main`` arriba, ``bottom`` al pie). Como las secciones, todo filtrado por
    permiso acá: el frontend solo lo dibuja.
    """
    from .teams import membership

    # Las secciones del trabajo del comercio piden uno elegido. Un comerciante
    # sin comercio ya no tiene esos permisos, pero el admin los tiene todos:
    # sin esto veía Pedidos, Imprimir... y cada uno lo mandaba a crear un
    # comercio (2026-11-19, al pasar la administración a esta barra).
    has_team = membership(user) is not None
    can = lambda permission: has_team and user_has_permission(user, permission)  # noqa: E731
    # Sin comercio, las secciones del comercio se muestran igual pero en gris
    # (``disabled``): las que su rol permitiría, sin funciones ni números, y al
    # tocarlas la barra avisa que primero hay que crear un comercio o sumarse
    # a uno (2026-11-19, pedido del usuario). Con comercio, lo de siempre.
    show = can if has_team else (lambda permission: _role_has_permission(user, permission))  # noqa: E731
    items = []

    def add(key, label, icon, url, links, match=(), badge=None, place="main"):
        disabled = not has_team and key in MERCHANT_SECTIONS
        items.append({
            "key": key, "label": label, "icon": icon, "url": url,
            "links": [] if disabled else _links(user, links),
            "match": list(match), "badge": None if disabled else badge, "place": place,
            "disabled": disabled, "description": SECTION_DESCRIPTIONS.get(key, ""),
        })

    # Quien administra y no está en ningún comercio tiene por Inicio el
    # resumen de la plataforma (el panel del comerciante no tendría nada).
    overview = any(user_has_permission(user, key) for key in ("users.view", "orders.view_all", "support.view_all"))
    home_overview = overview and not has_team
    add("home", "Inicio", "house-simple", "resumen_plataforma.html" if home_overview else "dashboard.html", [],
        match=("dashboard.html",) if home_overview else ())
    if show("orders.view"):
        add(
            "orders", "Pedidos", "package", "pedidos.html",
            [
                ("Mis pedidos", "pedidos.html", None),
                ("Escanear", "escanear.html", None),
                ("Importar planilla", "importar.html", "orders.import"),
                ("Cambiar estado", "estado_pedidos.html", "orders.dispatch"),
                ("Otro transportista", "despachar.html", "orders.dispatch"),
                ("Exportar", "exportar_pedidos.html", "orders.export"),
            ],
            match=("direcciones.html", "cargar_seguimientos.html", "planilla_retiro.html",
                   "envios_andreani.html", "importar_empretienda.html"),
            badge="orders",
        )
    if show("labels.batch") or show("documents.view"):
        add(
            "print", "Imprimir", "printer", "imprimir_rotulos.html" if show("labels.batch") else "documentos.html",
            [
                ("Imprimir rótulos", "imprimir_rotulos.html", "labels.batch"),
                ("Documentos", "documentos.html", "documents.view"),
                ("Cola de impresión", "cola_impresion.html", "labels.batch"),
                ("Impresoras", "impresoras.html", "printers.manage"),
            ],
            badge="print" if can("labels.batch") else None,
        )
    if show("labels.view"):
        add(
            "design", "Diseño de rótulos", "squares-four", "mis_plantillas.html",
            [
                ("Mis plantillas", "mis_plantillas.html", None),
                ("Nueva plantilla", "galeria_plantillas.html", "labels.template_create"),
                ("Desde una foto", "importar_rotulo.html", "processing.import"),
            ],
            match=("editor_rotulos.html", "versiones_plantilla.html"),
        )
    # Estadísticas (2026-12-02, antes al pie del Inicio y en una pestaña de Mi
    # comercio): una página propia, con su período.
    if any(can(key) for key in ("stats.dispatch", "stats.carriers", "stats.buyers")):
        add("stats", "Estadísticas", "chart-bar", "estadisticas.html", [])
    if show("stores.manage"):
        add(
            "stores", "Tiendas", "storefront", "tiendas.html",
            # "Mis tiendas" primero, como las otras secciones: si no, la
            # pantalla principal no estaba en la lista y la única función
            # parecía otra cosa (2026-12-10).
            [("Mis tiendas", "tiendas.html", None),
             ("Rótulos pedidos por la tienda", "rotulos_tienda.html", "orders.view")],
            match=("integraciones.html",),
        )
    if show("carriers.manage"):
        from apps.carriers.providers import all_providers

        carriers = [(provider.name, f"transportista.html?carrier={provider.code}", None) for provider in all_providers()]
        add(
            "carriers", "Transportistas y tarifas", "truck", carriers[0][1] if carriers else "tarifas_envio.html",
            carriers + [
                ("Tarifas", "tarifas_envio.html", None),
                ("Precio en el checkout", "checkout_transportistas.html", None),
            ],
            match=("andreani.html", "checkout_andreani.html"),
        )
    business = [
        ("Datos del comercio", "equipo.html#datos", None),
        ("Miembros y perfiles", "equipo.html#miembros", None),
        ("Actividad", "equipo.html#actividad", None),
    ]
    business = [row for row in business if row[0] == "Datos del comercio"
                or (row[0] in ("Miembros y perfiles", "Actividad") and can("team.manage"))]
    if not has_team:
        business = []
    # Sin comercio, "Mi comercio" es donde se crea uno o se suma a uno.
    add("business", "Mi comercio", "users-three", "equipo.html" if has_team else "comercio_inicio.html", business,
        match=("perfiles_equipo.html", "actividad_equipo.html", "comercio_inicio.html", "invitaciones.html"))
    add(
        "help", "Ayuda", "lifebuoy", "ayuda.html",
        [
            ("Preguntas frecuentes", "ayuda.html#preguntas", None),
            ("Escribir a soporte", "ayuda.html#nuevo-mensaje", "support.create"),
            ("Avisos", "notificaciones.html", None),
        ],
        match=("notificaciones.html",),
        place="bottom",
    )
    # La administración de la plataforma es una sección más (2026-11-19): antes
    # sus páginas tenían su propio menú (admin_sidebar.js) y otro aspecto. La ve
    # el admin y el personal de la plataforma con alguna de sus pantallas; cada
    # una con el mismo permiso que pide su página. Roles es IsAdminUser.
    admin_links = _links(user, [
        ("Usuarios", "gestionuser.html", "users.view"),
        ("Comercios", "comercios.html", "users.view"),
        ("Todos los pedidos", "pedidos_admin.html", "orders.view_all"),
        ("Reportes", "reportes.html", "reports.view"),
        ("Registros de auditoría", "auditoria.html", "audit.view"),
        ("Mensajes de soporte", "soporte_admin.html", "support.view_all"),
        ("Comercios dados de baja", "comercios_baja.html", "users.view"),
        ("Catálogos", "catalogos.html", "catalogs.manage"),
        ("Estado del sistema", "estado_sistema.html", "monitoring.view"),
    ])
    if user.is_staff:
        admin_links.insert(1, {"label": "Roles y permisos", "url": "roles.html"})
    # Con un comercio, el Inicio es el del comercio: el resumen va acá.
    if overview and has_team:
        admin_links.insert(0, {"label": "Resumen", "url": "resumen_plataforma.html"})
    if admin_links:
        items.append({
            "key": "admin", "label": "Administración", "icon": "shield-check", "url": admin_links[0]["url"],
            "links": admin_links, "match": ["comercio_usuario.html"], "badge": None,
            "place": "main", "disabled": False, "description": "",
        })
    return items


def onboarding(user):
    """``{"steps": [...]}`` para el dueño del comercio actual; ``None`` para
    un empleado, el admin o quien no tiene comercio (la guía es de quien arma
    el comercio)."""
    from apps.carriers.models import CarrierAccount
    from apps.integrations.models import StoreConnection
    from apps.labels.models import LabelTemplate

    from .models import AccountSettings, TeamMember
    from .teams import membership

    member = membership(user)
    if get_effective_role(user) == "admin" or member is None or member.role != TeamMember.Role.OWNER:
        return None
    # Los datos son del comercio (su usuario de datos), no de la persona.
    user = member.team.data_user
    settings_row = AccountSettings.objects.filter(user=user).first()
    steps = [
        {
            "key": "store",
            "label": "Conectá tu tienda",
            "url": "tiendas.html",
            "done": StoreConnection.objects.filter(owner=user, status=StoreConnection.Status.ACTIVE).exists(),
        },
        {
            "key": "account",
            "label": "Completá los datos del comercio",
            # La pestaña Datos del comercio de Mi comercio.
            "url": "equipo.html#datos",
            "done": bool(settings_row and (settings_row.sender_name or settings_row.legal_name)),
        },
        {
            "key": "template",
            "label": "Elegí la plantilla de tus rótulos",
            "url": "mis_plantillas.html",
            "done": LabelTemplate.objects.filter(owner=user, is_active=True).exists()
            or bool(settings_row and settings_row.default_template_id),
        },
        {
            "key": "carrier",
            "label": "Cargá tu transportista",
            "url": "pedidos.html",
            "done": CarrierAccount.objects.filter(owner=user, is_active=True).exists()
            or bool(settings_row and settings_row.default_carrier),
        },
    ]
    return {"steps": steps, "done": sum(step["done"] for step in steps), "total": len(steps)}
