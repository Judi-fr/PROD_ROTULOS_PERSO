"""Cancelar en la app un pedido de Tiendanube lo cancela también en la tienda
(2026-12-02). El otro sentido (cancelado en la tienda -> cancelado acá) ya
entraba por order/cancelled y se prueba en test_tiendanube_status_sync."""

from django.test import override_settings

from apps.orders.ingestion import create_order_from_data, upsert_store_order
from apps.orders.models import Order

from apps.integrations.events import process_due_events
from apps.integrations.models import IntegrationEvent, StoreConnection
from apps.integrations.providers import get_provider
from apps.integrations.stores import PUSH_CANCEL_EVENT
from apps.integrations.tests.helpers import auth_headers_for
from apps.integrations.tests.test_store_integration_base import tiendanube_order
from .test_tiendanube_fulfillment import StoreOrderTestCase
from .test_tiendanube_oauth import TEST_SETTINGS

ORDER_PATH = "orders/871254203"
CANCEL_PATH = f"{ORDER_PATH}/cancel"


@override_settings(**TEST_SETTINGS)
class CancelInStoreTests(StoreOrderTestCase):
    def cancel_events(self):
        return IntegrationEvent.objects.filter(event_type=PUSH_CANCEL_EVENT)

    def cancel_here(self):
        self.order.status = Order.Status.CANCELLED
        self.order.save()

    def test_cancelar_desde_la_app_lo_cancela_en_tiendanube(self):
        self.api.set("GET", ORDER_PATH, 200, tiendanube_order(status="open"))
        self.api.set("POST", CANCEL_PATH, 200, tiendanube_order(status="cancelled"))
        url = f"/api/v1/orders/{self.order.pk}/cancel/"

        response = self.client.post(url, **auth_headers_for(self.owner))

        self.assertEqual(response.status_code, 200, response.content)
        event = self.cancel_events().get()
        self.assertEqual(event.payload, {"order_id": self.order.pk})
        process_due_events()
        event.refresh_from_db()
        self.assertEqual(event.status, IntegrationEvent.Status.DONE, event.last_error)
        calls = self.api.calls_to("POST", CANCEL_PATH)
        self.assertEqual(len(calls), 1)
        self.assertEqual(calls[0]["json"], {"reason": "other", "email": True, "restock": True})

    def test_el_pedido_avisa_que_la_tienda_tambien_se_entera(self):
        response = self.client.get(f"/api/v1/orders/{self.order.pk}/", **auth_headers_for(self.owner))

        self.assertTrue(response.data["store_receives_cancel"])

    def test_si_la_tienda_ya_lo_tenia_cancelado_no_lo_cancela_de_nuevo(self):
        self.api.set("GET", ORDER_PATH, 200, tiendanube_order(status="cancelled"))
        self.cancel_here()

        process_due_events()

        self.assertEqual(self.api.calls_to("POST", CANCEL_PATH), [])
        self.assertEqual(self.cancel_events().get().status, IntegrationEvent.Status.DONE)

    def test_cancelado_por_la_tienda_no_se_le_devuelve(self):
        provider = get_provider("tiendanube")
        upsert_store_order(self.connection, provider.normalize_order(tiendanube_order(status="cancelled", updated_at="2026-09-11T10:00:00+0000")))

        self.assertEqual(Order.objects.get(pk=self.order.pk).status, Order.Status.CANCELLED)
        self.assertFalse(self.cancel_events().exists())

    def test_si_tiendanube_lo_rechaza_falla_sin_marcar_la_tienda_con_error(self):
        self.api.set("GET", ORDER_PATH, 200, tiendanube_order(status="open"))
        self.api.set("POST", CANCEL_PATH, 422, {"description": "Order cannot be cancelled"})
        self.cancel_here()

        process_due_events()

        self.assertEqual(self.cancel_events().get().status, IntegrationEvent.Status.FAILED)
        self.connection.refresh_from_db()
        self.assertEqual(self.connection.status, StoreConnection.Status.ACTIVE)

    def test_cancelar_no_manda_aviso_de_despacho(self):
        self.cancel_here()

        self.assertFalse(IntegrationEvent.objects.exclude(event_type=PUSH_CANCEL_EVENT).exists())

    def test_pedido_cargado_a_mano_no_avisa(self):
        manual, _ = create_order_from_data(
            self.owner_biz,
            {"destinatario": "Ana", "domicilio": "Calle 1", "ciudad": "La Plata"},
            source=Order.Source.MANUAL,
        )
        manual.status = Order.Status.CANCELLED
        manual.save()

        self.assertFalse(self.cancel_events().exists())

    def test_tienda_desconectada_no_avisa(self):
        StoreConnection.objects.filter(pk=self.connection.pk).update(status=StoreConnection.Status.REVOKED)
        self.order = Order.objects.get(pk=self.order.pk)

        self.cancel_here()

        self.assertFalse(self.cancel_events().exists())
