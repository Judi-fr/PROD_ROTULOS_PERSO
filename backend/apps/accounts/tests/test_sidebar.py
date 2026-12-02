"""La barra lateral del comerciante (2026-11-18): la arma el backend, filtrada
por permiso, y el frontend (app_sidebar.js) solo la dibuja."""

from rest_framework.test import APITestCase

from apps.accounts.tests.team_helpers import new_business

from .test_team_permissions import add_employee, bearer, make_user

URL = "/api/v1/auth/users/me/dashboard/"


def sidebar(client, user):
    return {item["key"]: item for item in client.get(URL, **bearer(user)).data["sidebar"]}


class SidebarTests(APITestCase):
    def setUp(self):
        self.owner = make_user("owner@example.com")
        new_business(self.owner)

    def test_owner_gets_every_section_in_order(self):
        items = sidebar(self.client, self.owner)
        # Desde 2026-12-02 los ajustes (comercio, tiendas, transportistas,
        # impresoras) van juntos en Configuración, al pie, y las estadísticas
        # tienen su propio ítem.
        self.assertEqual(
            list(items), ["home", "orders", "print", "design", "stats", "settings", "help"]
        )
        self.assertEqual(items["home"]["url"], "dashboard.html")
        self.assertEqual(items["orders"]["badge"], "orders")
        self.assertEqual(items["print"]["badge"], "print")
        self.assertEqual(items["help"]["place"], "bottom")
        self.assertEqual(items["stats"]["url"], "estadisticas.html")
        self.assertEqual(items["settings"]["url"], "configuracion.html")
        self.assertEqual(items["settings"]["place"], "bottom")
        self.assertIn("tiendas.html", items["settings"]["match"])
        self.assertIn("impresoras.html", items["settings"]["match"])
        self.assertNotIn("impresoras.html", [link["url"] for link in items["print"]["links"]])
        self.assertIn("editor_rotulos.html", items["design"]["match"])

    def test_settings_groups_every_adjustment(self):
        data = self.client.get(URL, **bearer(self.owner)).data
        groups = {group["key"]: group for group in data["settings"]}
        self.assertEqual(list(groups), ["business", "stores", "carriers", "printing"])
        carriers = [link["url"] for link in groups["carriers"]["links"]]
        self.assertIn("transportista.html?carrier=andreani", carriers)
        self.assertIn("tarifas_envio.html", carriers)
        self.assertIn("checkout_transportistas.html", carriers)
        self.assertEqual(groups["stores"]["url"], "tiendas.html")
        self.assertEqual([link["url"] for link in groups["printing"]["links"]], ["impresoras.html"])
        # La barra lista los grupos como funciones de Configuración.
        settings = sidebar(self.client, self.owner)["settings"]
        self.assertEqual(
            [link["label"] for link in settings["links"]],
            ["Mi comercio y equipo", "Tiendas", "Transportistas y tarifas", "Impresión"],
        )

    def test_employee_sees_only_what_their_accesses_allow(self):
        deposito, _ = add_employee(self.owner, "dep@example.com", profile="Depósito")
        items = sidebar(self.client, deposito)
        self.assertNotIn("design", items)
        self.assertNotIn("stats", items)
        self.assertIn("orders", items)
        # En Configuración solo los datos del comercio (no maneja tiendas,
        # transportistas, impresoras ni el equipo).
        groups = self.client.get(URL, **bearer(deposito)).data["settings"]
        self.assertEqual([group["key"] for group in groups], ["business"])
        self.assertEqual([link["url"] for link in groups[0]["links"]], ["equipo.html#datos"])
        self.assertEqual([link["url"] for link in items["settings"]["links"]], ["equipo.html#datos"])

    def test_admin_also_gets_administration_at_the_bottom(self):
        admin = make_user("admin@example.com", group="admin")
        admin.is_staff = True
        admin.save()
        items = sidebar(self.client, admin)
        self.assertEqual(items["admin"]["url"], "gestionuser.html")
        # Desde 2026-11-19 es una sección del menú, con sus pantallas adentro
        # (antes las páginas de admin tenían su propio menú).
        self.assertEqual(items["admin"]["place"], "main")
        links = [link["url"] for link in items["admin"]["links"]]
        self.assertEqual(
            links,
            ["gestionuser.html", "roles.html", "comercios.html", "pedidos_admin.html", "reportes.html", "auditoria.html",
             "soporte_admin.html", "comercios_baja.html", "catalogos.html", "estado_sistema.html"],
        )
        self.assertIn("comercio_usuario.html", items["admin"]["match"])

    def test_admin_without_a_business_gets_no_merchant_sections(self):
        admin = make_user("admin2@example.com", group="admin")
        admin.is_staff = True
        admin.save()
        items = sidebar(self.client, admin)
        # Sin comercio las secciones del comercio vienen en gris (disabled),
        # sin funciones ni números.
        self.assertEqual(list(items), ["home", "orders", "print", "design", "settings", "help", "admin"])
        for key in ("orders", "print", "design"):
            self.assertTrue(items[key]["disabled"], key)
            self.assertEqual(items[key]["links"], [], key)
            self.assertIsNone(items[key]["badge"], key)
        self.assertFalse(items["admin"]["disabled"])
        self.assertEqual(items["settings"]["url"], "comercio_inicio.html")
        # Sin comercio, su Inicio es el resumen de la plataforma.
        self.assertEqual(items["home"]["url"], "resumen_plataforma.html")
        self.assertNotIn("resumen_plataforma.html", [link["url"] for link in items["admin"]["links"]])
        new_business(admin)
        items = sidebar(self.client, admin)
        self.assertIn("orders", items)
        self.assertFalse(items["orders"]["disabled"])
        self.assertTrue(items["orders"]["links"])
        # Con comercio, el Inicio es el del comercio y el resumen va en Administración.
        self.assertEqual(items["home"]["url"], "dashboard.html")
        self.assertEqual(items["admin"]["links"][0]["url"], "resumen_plataforma.html")

    def test_merchant_without_a_business_sees_the_sections_in_grey(self):
        alone = make_user("solo@example.com")
        items = sidebar(self.client, alone)
        self.assertEqual(list(items), ["home", "orders", "print", "design", "settings", "help"])
        self.assertTrue(all(items[key]["disabled"] for key in ("orders", "print", "design")))
        self.assertFalse(items["home"]["disabled"])
        # Sin comercio, Configuración es donde se crea uno o se suma a uno.
        self.assertFalse(items["settings"]["disabled"])
        self.assertEqual(items["settings"]["url"], "comercio_inicio.html")
        self.assertEqual(items["settings"]["links"], [])
        self.assertEqual(self.client.get(URL, **bearer(alone)).data["settings"], [])

    def test_owner_sections_are_not_disabled(self):
        self.assertFalse(any(item["disabled"] for item in sidebar(self.client, self.owner).values()))

    def test_merchant_gets_no_administration(self):
        self.assertNotIn("admin", sidebar(self.client, self.owner))

    def test_platform_staff_sees_only_their_admin_screens(self):
        from django.contrib.auth.models import Group

        from apps.accounts.models import GroupRolePermission, RolePermission

        staff = make_user("reportes@example.com", group="reportes")
        group = Group.objects.get(name="reportes")
        GroupRolePermission.objects.create(group=group, permission=RolePermission.objects.get(key="reports.view"))
        items = sidebar(self.client, staff)
        self.assertEqual([link["url"] for link in items["admin"]["links"]], ["reportes.html"])
        self.assertEqual(items["admin"]["url"], "reportes.html")
