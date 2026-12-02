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


def _links(user, candidates):
    return [{"label": label, "url": url} for label, url, permission in candidates if permission is None or user_has_permission(user, permission)]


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
MERCHANT_SECTIONS = ("orders", "print", "design", "stats")


# Las páginas que se abren desde Configuración: con cualquiera de ellas
# abierta, Configuración queda marcada en la barra.
SETTINGS_PAGES = (
    "configuracion.html", "equipo.html", "perfiles_equipo.html", "actividad_equipo.html",
    "comercio_inicio.html", "invitaciones.html", "tiendas.html", "integraciones.html", "rotulos_tienda.html",
    "importar_empretienda.html", "transportista.html", "andreani.html", "tarifas_envio.html",
    "checkout_transportistas.html", "checkout_andreani.html", "impresoras.html",
)


def build_settings(user):
    """Los grupos de Configuración (``configuracion.html`` y la barra lateral):
    ``[{key, title, icon, description, url, links: [{label, url}]}]``, cada
    función con el mismo permiso que pide su pantalla. Un grupo sin ninguna
    función que la persona pueda usar no aparece ("Datos del comercio" la ve
    cualquiera del comercio)."""
    from apps.carriers.providers import all_providers

    candidates = [
        ("business", "Mi comercio y equipo", "users-three",
         "Los datos del comercio, quiénes trabajan en él y qué hizo cada uno.",
         [("Datos del comercio", "equipo.html#datos", None),
          ("Miembros y perfiles", "equipo.html#miembros", "team.manage"),
          ("Actividad del equipo", "equipo.html#actividad", "team.manage")]),
        ("stores", "Tiendas", "storefront",
         "Conectá tus tiendas y elegí cómo se imprimen sus rótulos.",
         [("Tiendas conectadas", "tiendas.html", "stores.manage"),
          ("Rótulos pedidos por la tienda", "rotulos_tienda.html", "stores.manage")]),
        ("carriers", "Transportistas y tarifas", "truck",
         "Tus cuentas de transportista, tus tarifas y el precio del envío en el checkout.",
         [*[(provider.name, f"transportista.html?carrier={provider.code}", "carriers.manage")
            for provider in all_providers()],
          ("Tarifas de envío", "tarifas_envio.html", "carriers.manage"),
          ("Precio en el checkout", "checkout_transportistas.html", "carriers.manage")]),
        ("printing", "Impresión", "printer",
         "Las impresoras y el programa que imprime directo desde tu computadora.",
         [("Impresoras", "impresoras.html", "printers.manage")]),
    ]
    groups = []
    for key, title, icon, description, candidates_links in candidates:
        links = _links(user, candidates_links)
        if links:
            groups.append({"key": key, "title": title, "icon": icon, "description": description,
                           "url": links[0]["url"], "links": links})
    return groups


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
            "disabled": disabled,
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
                ("Exportar", "exportar_pedidos.html", "orders.export"),
            ],
            match=("despachar.html", "direcciones.html", "cargar_seguimientos.html", "planilla_retiro.html",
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
    # Configuración (2026-12-02, pedido del usuario: "agrupá todas las opciones
    # de configuración y de ajustes en una opción"): el comercio y su equipo,
    # las tiendas, los transportistas y las impresoras, en una página con un
    # grupo por tema (build_settings). Sin comercio es donde se crea uno o se
    # suma a uno.
    groups = build_settings(user) if has_team else []
    add(
        "settings", "Configuración", "gear-six", "configuracion.html" if has_team else "comercio_inicio.html",
        [(group["title"], group["url"], None) for group in groups],
        match=SETTINGS_PAGES,
        place="bottom",
    )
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
            "place": "main", "disabled": False,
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
