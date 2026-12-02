"""El recorrido de un pedido de cada plataforma de tiendas, de punta a punta y
por la API como el frontend (QA de integraciones, 2026-12): la tienda se
conecta, sus pedidos entran y se ven en Mis pedidos filtrando por ella, se
imprime su rótulo, se despacha con un transportista (cotizar, crear envío,
rótulo + etiqueta, seguimiento, cancelar), el despacho vuelve a la tienda y las
acciones desde el admin de la tienda (rótulos, planilla, despachar) responden.

Cada plataforma tiene sus propios tests; este existe para que una rotura en la
COSTURA entre la tienda, los pedidos, los rótulos y los transportistas aparezca
acá. Las tiendas se simulan con los mismos dobles que sus tests
(``FakeTiendanubeApi``, ``FakeShopify``, ``FakeVtex``, ``FakeMagento``) y el
transportista es el Andreani simulado. WooCommerce y Empretienda se probaron en
vivo (``docs/qa-integraciones-2026-12.md``); Empretienda además está en
``apps/orders/tests/test_commercial_flow.py``.
"""

import base64
import hashlib
import hmac
import io
import json
import time
from unittest.mock import patch
from urllib.parse import urlparse

from django.core.cache import cache
from django.test import override_settings
from django.utils import timezone
from pypdf import PdfReader
from rest_framework.test import APITestCase

from apps.accounts.tests.team_helpers import new_business
from apps.carriers.andreani.tests.fake_andreani import PASSWORD, QA, USER, AndreaniTestMixin, event
from apps.carriers.andreani.tests.test_printing import andreani_label
from apps.integrations.events import process_due_events
from apps.integrations.models import IntegrationEvent
from apps.integrations.providers import get_provider
from apps.integrations.providers.magento.tests.fake_magento import MAGENTO_SETTINGS, MagentoTestMixin, magento_order
from apps.integrations.providers.shopify.tests.test_shopify_connection import SHOPIFY_SETTINGS, ShopifyTestMixin
from apps.integrations.providers.shopify.tests.test_shopify_orders import OPEN_FULFILLMENT_ORDER, shopify_order
from apps.integrations.providers.shopify.tests.test_shopify_print import id_token
from apps.integrations.providers.tiendanube.tests.test_tiendanube_oauth import TEST_SETTINGS as TIENDANUBE_SETTINGS
from apps.integrations.providers.tiendanube.tests.test_tiendanube_sync import FakeTiendanubeApi
from apps.integrations.providers.vtex.tests.fake_vtex import VTEX_SETTINGS, VtexTestMixin, invoice, vtex_order
from apps.integrations.models import StoreConnection
from apps.integrations.stores import PUSH_FULFILLMENT_EVENT, enqueue_initial_import, enqueue_store_setup
from apps.integrations.tests.helpers import make_user
from apps.integrations.tests.test_store_integration_base import tiendanube_order
from apps.orders.models import Order

API = "/api/v1"
BASE_URL = "https://rotulos.example.com"
CONTRACT = "400006709"


def pdf_pages(content):
    return len(PdfReader(io.BytesIO(content)).pages)


def body_of(response):
    return b"".join(response.streaming_content) if response.streaming else response.content


class PlatformFlow(AndreaniTestMixin):
    """Lo común a todas las plataformas; cada subclase conecta su tienda, trae
    tres pedidos y sabe ver en su doble que el despacho llegó."""

    platform = ""
    has_admin_actions = True

    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        super().setUp()
        patcher = patch(
            "apps.carriers.andreani.client.AndreaniClient.label", autospec=True,
            side_effect=lambda client, number, **kw: andreani_label(number),
        )
        patcher.start()
        self.addCleanup(patcher.stop)
        self.person = make_user(f"{self.platform}@example.com")
        self.business = new_business(self.person)
        self.client.force_authenticate(self.person)

    def route_requests(self, platform_request):
        """Andreani y la tienda simulada parchean el mismo ``requests.request``
        global: gana el último. Este reparte por URL entre los dos dobles."""
        def route(method, url, *args, **kwargs):
            target = self.andreani.request if url.startswith(QA) else platform_request
            return target(method, url, *args, **kwargs)

        patcher = patch("requests.request", side_effect=route)
        patcher.start()
        self.addCleanup(patcher.stop)

    # Lo que cambia por plataforma -------------------------------------------
    def connect_and_import(self):  # -> StoreConnection con 3 pedidos traídos
        raise NotImplementedError

    def assert_dispatch_reached_store(self, order):
        raise NotImplementedError

    def store_action(self, connection, order, action):  # -> respuesta de print-link
        raise NotImplementedError

    def open_link(self, url):
        return self.client.get(urlparse(url).path)

    # El recorrido ------------------------------------------------------------
    def call(self, method, path, data=None, expected=200):
        response = getattr(self.client, method)(f"{API}{path}", data, format="json")
        if response.status_code != expected:
            self.fail(f"{method.upper()} {path} → {response.status_code} (se esperaba {expected}): {getattr(response, 'data', '')}")
        return response

    def run_flow(self):
        connection = self.connect_and_import()
        self.assertEqual(connection.owner, self.business)

        # 1. Los pedidos entran y se ven en Mis pedidos filtrando por la tienda.
        listed = self.call("get", f"/orders/?store={connection.pk}").data["results"]
        self.assertEqual(len(listed), 3, listed)
        self.assertEqual(self.call("get", "/integrations/stores/").data["results"][0]["platform"], self.platform)
        first, second, third = sorted(Order.objects.filter(store_connection=connection), key=lambda o: o.pk)

        # 2. Rótulos del lote.
        batch = self.call("post", "/labels/batch/", {"order_ids": [first.pk, second.pk]}, expected=202).data
        document = batch.get("document", batch)
        self.assertEqual(document["status"], "ready", batch)
        self.assertEqual(pdf_pages(body_of(self.call("get", f"/documents/{document['id']}/download/"))), 2)

        # 3. Despachar con Andreani: cuenta, cotizar, crear, imprimir, seguimiento.
        self.call("put", "/carriers/accounts/andreani/", {
            "environment": "qa", "username": USER, "password": PASSWORD, "client_code": "CL0001",
            "contracts": [{"code": CONTRACT, "label": "Domicilio", "kind": "home"}],
            "sender_name": "Comercio", "origin_street": "Av. Corrientes", "origin_number": "1234",
            "origin_postal_code": "1043", "origin_city": "CABA",
        }, expected=201)
        quote = self.call("post", "/carriers/shipments/quote/", {"carrier": "andreani", "order_ids": [first.pk], "contract": CONTRACT}).data
        self.assertGreater(float(quote["total"]), 0, quote)
        created = self.call("post", "/carriers/shipments/", {"carrier": "andreani", "order_ids": [first.pk, second.pk], "contract": CONTRACT}).data
        self.assertEqual((created["created"], created["failed"]), (2, 0), created)
        shipment, other = created["results"]
        printed = self.call("post", "/carriers/shipments/print/", {"shipment_ids": [shipment["id"]]})
        self.assertGreaterEqual(pdf_pages(body_of(printed)), 2)  # rótulo + etiqueta

        # 4. Andreani lo admite: el pedido pasa a despachado y eso vuelve a la tienda.
        self.andreani.traces.setdefault(shipment["tracking_number"], []).append(event("Admision", "2026-12-02T10:00:00.000"))
        self.call("post", f"/carriers/shipments/{shipment['id']}/refresh/")
        first.refresh_from_db()
        self.assertEqual((first.status, first.carrier, first.tracking_number), (Order.Status.DISPATCHED, "Andreani", shipment["tracking_number"]))
        process_due_events()
        push = IntegrationEvent.objects.filter(event_type=PUSH_FULFILLMENT_EVENT, resource_id=first.external_id).first()
        self.assertIsNotNone(push, "el despacho no se encoló para la tienda")
        self.assertEqual(push.status, IntegrationEvent.Status.DONE, push.last_error)
        self.assert_dispatch_reached_store(first)

        # 5. Cancelar el otro envío deja el pedido listo para mandarlo de nuevo.
        self.call("post", f"/carriers/shipments/{other['id']}/cancel/")
        second.refresh_from_db()
        self.assertEqual(second.tracking_number, "")

        # 6. Las acciones desde el admin de la tienda.
        if not self.has_admin_actions:
            return
        for action in ("labels", "manifest", "dispatch"):
            response = self.store_action(connection, third, action)
            self.assertEqual(response.status_code, 200, (action, getattr(response, "data", response.content[:300])))
            self.assertEqual(response.data["missing"], [], action)
            document = self.open_link(response.data["url"])
            self.assertEqual(document.status_code, 200, action)
            self.assertTrue(body_of(document).startswith(b"%PDF"), action)
        third.refresh_from_db()
        self.assertEqual((third.status, third.carrier), (Order.Status.PREPARING, "Andreani"))


@override_settings(**TIENDANUBE_SETTINGS, INTEGRATIONS_PUBLIC_BASE_URL=BASE_URL, ANDREANI_API_BASE_QA=QA)
class TiendanubeEndToEndTests(PlatformFlow, APITestCase):
    platform = "tiendanube"

    def setUp(self):
        super().setUp()
        self.api = FakeTiendanubeApi()
        self.route_requests(self.api)

    def connect_and_import(self):
        connection = StoreConnection.objects.create(
            owner=self.business, platform="tiendanube", external_store_id="555", name="Tienda", access_token="tok-1"
        )
        remote = [tiendanube_order(id=n, number=1000 + n) for n in (1, 2, 3)]
        self.api.set_handler("GET", "orders", lambda params: (200, remote) if params["page"] == 1 else (404, {}))
        for order in remote:
            self.api.set("GET", f"orders/{order['id']}", 200, order)
            self.api.set("GET", f"orders/{order['id']}/fulfillment-orders", 200, [{"id": f"fo-{order['id']}", "status": "UNPACKED"}])
            self.api.set("PATCH", f"orders/{order['id']}/fulfillment-orders/fo-{order['id']}", 200, {})
        enqueue_initial_import(connection)
        process_due_events()
        process_due_events()
        return connection

    def assert_dispatch_reached_store(self, order):
        patches = [call["json"] for call in self.api.calls_to("PATCH", f"orders/{order.external_id}/fulfillment-orders/fo-{order.external_id}")]
        self.assertEqual(patches[-1]["status"], "DISPATCHED")
        self.assertEqual(patches[-1]["tracking_info"]["code"], order.tracking_number)

    def store_action(self, connection, order, action):
        return self.client.post(
            f"{API}/integrations/tiendanube/print-link/",
            {"store": connection.external_store_id, "ids": [order.external_id], "action": action}, format="json",
        )

    def test_un_pedido_de_tiendanube_de_punta_a_punta(self):
        self.run_flow()


@override_settings(**{**SHOPIFY_SETTINGS, "ANDREANI_API_BASE_QA": QA})
class ShopifyEndToEndTests(PlatformFlow, ShopifyTestMixin, APITestCase):
    platform = "shopify"

    def connect_and_import(self):
        connection = self._connection(owner=self.business)
        gids = [f"gid://shopify/Order/{n}" for n in (1, 2, 3)]
        for n, gid in zip((1, 2, 3), gids):
            self.fake.orders[gid] = shopify_order(n)
        self.fake.order_pages = [gids]
        self.fake.fulfillment_orders = [OPEN_FULFILLMENT_ORDER]
        enqueue_initial_import(connection)
        process_due_events()
        return connection

    def assert_dispatch_reached_store(self, order):
        created = self.fake.mutations("fulfillmentCreate")
        self.assertEqual(created[-1]["fulfillment"]["trackingInfo"]["number"], order.tracking_number)
        self.assertEqual(created[-1]["fulfillment"]["trackingInfo"]["company"], "Andreani")

    def store_action(self, connection, order, action):
        self.client.force_authenticate(None)
        try:
            return self.client.post(
                f"{API}/integrations/shopify/print-link/",
                {"ids": [f"gid://shopify/Order/{order.external_id}"], "action": action}, format="json",
                HTTP_AUTHORIZATION=f"Bearer {id_token()}",
            )
        finally:
            self.client.force_authenticate(self.person)

    def test_un_pedido_de_shopify_de_punta_a_punta(self):
        self.run_flow()


@override_settings(**{**VTEX_SETTINGS, "ANDREANI_API_BASE_QA": QA})
class VtexEndToEndTests(PlatformFlow, VtexTestMixin, APITestCase):
    platform = "vtex"

    def setUp(self):
        super().setUp()
        self.route_requests(self.vtex.request)

    def connect_and_import(self):
        self.vtex.orders = {f"{n}-01": vtex_order(f"{n}-01") for n in (1, 2, 3)}
        response = self.call("post", "/integrations/vtex/connect-manual/", {
            "account": "micuenta", "app_key": "vtexappkey-micuenta-ABCDEF", "app_token": "TOKENBUENO",
        }, expected=201)
        for _ in range(3):
            process_due_events()
        # VTEX lleva el seguimiento en la factura, que emite el ERP del comercio.
        for order in self.vtex.orders.values():
            order["packageAttachment"]["packages"] = [invoice()]
        return StoreConnection.objects.get(pk=response.data["id"])

    def assert_dispatch_reached_store(self, order):
        package = self.vtex.orders[order.external_id]["packageAttachment"]["packages"][0]
        self.assertEqual((package["trackingNumber"], package["courier"]), (order.tracking_number, "Andreani"))

    # VTEX no tiene acciones desde su admin (haría falta una app VTEX IO).
    has_admin_actions = False

    def test_un_pedido_de_vtex_de_punta_a_punta(self):
        self.run_flow()


@override_settings(**{**MAGENTO_SETTINGS, "INTEGRATIONS_PUBLIC_BASE_URL": BASE_URL, "ANDREANI_API_BASE_QA": QA})
class MagentoEndToEndTests(PlatformFlow, MagentoTestMixin, APITestCase):
    platform = "magento"

    def setUp(self):
        super().setUp()
        self.route_requests(self.magento.request)

    def connect_and_import(self):
        # La importación inicial trae los últimos 30 días: fechas de hoy.
        today = timezone.now().strftime("%Y-%m-%d %H:%M:%S")
        self.magento.orders = {n: magento_order(n, created_at=today, updated_at=today) for n in (11, 12, 13)}
        response = self.call("post", "/integrations/magento/connect-manual/", {
            "site_url": "mitienda.com.ar", "consumer_key": "ck123", "consumer_secret": "cs456",
            "access_token": "at789", "access_token_secret": "ats012",
        }, expected=201)
        for _ in range(3):
            process_due_events()
        return StoreConnection.objects.get(pk=response.data["id"])

    def assert_dispatch_reached_store(self, order):
        shipment = self.magento.shipments[-1]
        self.assertEqual(shipment["order_id"], int(order.external_id))
        self.assertEqual(shipment["tracks"][0]["track_number"], order.tracking_number)

    def store_action(self, connection, order, action):
        secret = get_provider("magento").ensure_webhook_secret(connection)
        body = json.dumps({"store": str(connection.pk), "ids": [order.external_id], "ts": int(time.time()), "action": action}).encode()
        signature = base64.b64encode(hmac.new(secret.encode(), body, hashlib.sha256).digest()).decode()
        return self.client.generic(
            "POST", f"{API}/integrations/magento/print-link/", body,
            content_type="application/json", HTTP_X_ROTULOS_SIGNATURE=signature,
        )

    def test_un_pedido_de_magento_de_punta_a_punta(self):
        self.run_flow()
