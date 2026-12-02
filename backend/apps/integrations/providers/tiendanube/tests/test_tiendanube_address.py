"""Dirección del rótulo de un pedido de Tiendanube sin dirección de envío.

En QA (2026-12-02) un pedido real entró con la dirección vacía: sin envío
(retiro en el local), Tiendanube no manda calle en ``shipping_address`` (o
manda "No informado"), y no se miraba la de facturación como en WooCommerce y
Shopify, así que el rótulo salía sin dirección."""

from django.test import SimpleTestCase

from apps.integrations.providers.tiendanube.provider import TiendanubeProvider
from apps.integrations.tests.test_store_integration_base import tiendanube_order

BILLING = {
    "billing_name": "Ana Gómez",
    "billing_address": "Belgrano",
    "billing_number": "120",
    "billing_floor": "2A",
    "billing_locality": "Centro",
    "billing_city": "Rosario",
    "billing_province": "Santa Fe",
    "billing_zipcode": "2000",
    "billing_country": "AR",
    "billing_phone": "341 555-0000",
}


class TiendanubeAddressTests(SimpleTestCase):
    def normalize(self, **overrides):
        return TiendanubeProvider().normalize_order(tiendanube_order(**overrides))

    def test_con_direccion_de_envio_usa_esa(self):
        order = self.normalize(**BILLING)

        self.assertEqual((order.street, order.city, order.postal_code), ("Av. Siempre Viva", "CABA", "1425"))

    def test_sin_direccion_de_envio_usa_la_de_facturacion(self):
        order = self.normalize(shipping_address=None, **BILLING)

        self.assertEqual(order.recipient_name, "Ana Gómez")
        self.assertEqual((order.street, order.number), ("Belgrano", "120"))
        self.assertEqual((order.city, order.state, order.postal_code), ("Rosario", "Santa Fe", "2000"))
        self.assertEqual(order.country, "Argentina")
        self.assertIn("Piso/Depto: 2A", order.reference)

    def test_retiro_con_no_informado_usa_la_de_facturacion(self):
        placeholder = {"address": "No informado", "city": "No informado", "country": "AR", "id": 0, "zipcode": "0000"}
        order = self.normalize(shipping_address=placeholder, shipping_pickup_type="pickup", **BILLING)

        self.assertEqual((order.street, order.city, order.postal_code), ("Belgrano", "Rosario", "2000"))

    def test_sin_ninguna_direccion_queda_vacia_con_el_nombre_del_contacto(self):
        order = self.normalize(shipping_address={})

        self.assertEqual(order.street, "")
        self.assertEqual(order.recipient_name, "Juan Pérez")
