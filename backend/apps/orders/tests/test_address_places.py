"""Direcciones con nombres oficiales: opciones (/geo/), alta, pedidos que entran,
corrección de un pedido, reportes y exportación."""

import csv
import io
from unittest.mock import patch

import requests
from django.core.cache import cache
from rest_framework.test import APITestCase

from apps.accounts import teams
from apps.accounts.tests.test_team_permissions import bearer, make_owner, make_user
from apps.audit.models import AuditLog
from apps.integrations.models import StoreConnection
from apps.integrations.providers.base import NormalizedOrder
from apps.orders.ingestion import create_order_from_data, upsert_store_order
from apps.orders.models import Address, Order
from apps.orders.places import place_counts

API = "/api/v1"
STREETS = "apps.orders.geo_views.requests.get"


class FakeStreets:
    def __init__(self, *names):
        self.names = names

    def raise_for_status(self):
        pass

    def json(self):
        return {"calles": [{"nombre": name} for name in self.names]}


class AddressPlacesBase(APITestCase):
    def setUp(self):
        cache.clear()
        self.owner = make_owner("duena@example.com")
        self.data_user = teams.data_owner(self.owner)
        self.auth = bearer(self.owner)

    def order(self, **data):
        row = {"destinatario": "Ana", "domicilio": "Mitre", "numero": "10", "ciudad": "La Plata", "provincia": "Buenos Aires", "cp": "1900"}
        return create_order_from_data(self.data_user, {**row, **data}, source="manual")[0]


class GeoApiTests(AddressPlacesBase):
    def test_options(self):
        provinces = self.client.get(f"{API}/geo/provinces/", **self.auth).data["provinces"]
        self.assertEqual(len(provinces), 24)
        rows = self.client.get(f"{API}/geo/localities/", {"state": "caba"}, **self.auth).data["localities"]
        self.assertIn(("Palermo", "Comuna 14"), {(row["name"], row["department"]) for row in rows})
        self.assertEqual(self.client.get(f"{API}/geo/localities/", {"state": "Narnia"}, **self.auth).data["localities"], [])

    def test_needs_a_session(self):
        for path in ("provinces/", "localities/", "streets/"):
            self.assertEqual(self.client.get(f"{API}/geo/{path}").status_code, 401)
        self.assertEqual(self.client.post(f"{API}/geo/check/", {}).status_code, 401)

    def test_check(self):
        body = {"city": "mar del plata", "state": "bs as", "postal_code": "3"}
        data = self.client.post(f"{API}/geo/check/", body, format="json", **self.auth).data
        self.assertEqual(data["address"]["city"], "Mar del Plata")
        self.assertIn("postal_code", data["errors"])

    def test_streets_are_asked_once_and_never_break_the_form(self):
        params = {"state": "caba", "department": "Comuna 14", "q": "scala"}
        with patch(STREETS, return_value=FakeStreets("AV RAUL SCALABRINI ORTIZ", "AV RAUL SCALABRINI ORTIZ")) as get:
            for _ in range(2):
                response = self.client.get(f"{API}/geo/streets/", params, **self.auth)
                self.assertEqual(response.data["streets"], ["Av Raul Scalabrini Ortiz"])
        self.assertEqual(get.call_count, 1)
        cache.clear()
        with patch(STREETS, side_effect=requests.Timeout) as get, self.assertLogs("apps.orders.geo_views", "WARNING"):
            for query in ("scala", "santa"):
                response = self.client.get(f"{API}/geo/streets/", {**params, "q": query}, **self.auth)
                self.assertEqual((response.status_code, response.data["streets"]), (200, []))
        self.assertEqual(get.call_count, 1)  # caído: no insiste en cada letra


class SavedAddressTests(AddressPlacesBase):
    def post(self, **data):
        body = {"recipient_name": "Ana", "street": "Bolívar", "city": "mar del plata", "state": "Buenos Aires", "postal_code": "7600"}
        return self.client.post(f"{API}/addresses/", {**body, **data}, format="json", **self.auth)

    def test_saved_with_the_official_name(self):
        data = self.post().data
        self.assertEqual((data["city"], data["department"], data["state"]), ("Mar del Plata", "General Pueyrredón", "Buenos Aires"))

    def test_an_impossible_postal_code_is_refused(self):
        response = self.post(postal_code="3")
        self.assertEqual(response.status_code, 400)
        self.assertIn("postal_code", response.data)
        self.assertEqual(self.post(postal_code="C1425ABC").status_code, 400)
        self.assertEqual(self.post(country="Uruguay", state="Maldonado", city="Punta del Este", postal_code="20100").status_code, 201)

    def test_an_old_bad_code_does_not_block_other_changes(self):
        address = Address.objects.create(user=self.data_user, street="Mitre", city="Rosario", postal_code="3")
        response = self.client.patch(f"{API}/addresses/{address.pk}/", {"is_default": True}, format="json", **self.auth)
        self.assertEqual(response.status_code, 200)

    def test_changing_the_city_drops_its_old_department(self):
        address_id = self.post().data["id"]
        response = self.client.patch(f"{API}/addresses/{address_id}/", {"city": "Barrio Nuevo"}, format="json", **self.auth)
        self.assertEqual(response.data["department"], "")


class IncomingOrderTests(AddressPlacesBase):
    def setUp(self):
        super().setUp()
        self.store = StoreConnection.objects.create(platform="tiendanube", external_store_id="1", owner=self.data_user, status="active")

    def incoming(self, **data):
        row = {"external_id": "9", "recipient_name": "Ana", "street": "Mitre", "city": "mar del plata", "state": "bs as", "postal_code": "7600"}
        return upsert_store_order(self.store, NormalizedOrder(**{**row, **data}))[0]

    def test_a_store_order_is_never_refused(self):
        order = self.incoming(postal_code="3")
        self.assertEqual((order.address.city, order.address.postal_code), ("Mar del Plata", "3"))
        data = self.client.get(f"{API}/orders/{order.pk}/", **self.auth).data
        self.assertIn("código postal", data["address"]["issue"])

    def test_the_store_does_not_undo_a_correction(self):
        order = self.incoming(postal_code="3")
        response = self.client.patch(f"{API}/orders/{order.pk}/address/", {"postal_code": "7600"}, format="json", **self.auth)
        self.assertEqual((response.status_code, response.data["address"]["issue"]), (200, ""))
        again = self.incoming(postal_code="3")
        self.assertEqual(Order.objects.get(pk=again.pk).address.postal_code, "7600")


class CorrectOrderAddressTests(AddressPlacesBase):
    def patch(self, order, auth=None, **data):
        return self.client.patch(f"{API}/orders/{order.pk}/address/", data, format="json", **(auth or self.auth))

    def test_the_address_book_and_other_orders_do_not_change(self):
        saved = Address.objects.create(user=self.data_user, recipient_name="Ana", street="Mitre", city="Rosario", postal_code="2000", is_default=True)
        first, second = (Order.objects.create(user=self.data_user, address=saved) for _ in range(2))
        self.assertEqual(self.patch(first, street="San Martín").status_code, 200)
        first.refresh_from_db()
        second.refresh_from_db()
        saved.refresh_from_db()
        self.assertEqual((first.address.street, second.address.street, saved.street), ("San Martín", "Mitre", "Mitre"))
        self.assertTrue(saved.is_default)
        self.assertEqual(first.address.origin, Address.Origin.SHIPMENT)

    def test_the_audit_does_not_keep_the_buyers_address(self):
        order = self.order()
        self.patch(order, street="Calle Secreta")
        log = AuditLog.objects.get(action="order.address_update")
        self.assertEqual(list(log.changes), ["street"])
        self.assertNotIn("Secreta", str(log.changes))

    def test_refused_when_it_already_left_or_is_not_theirs(self):
        order = self.order()
        self.assertEqual(self.patch(order, postal_code="3").status_code, 400)
        stranger = make_owner("otra@example.com")
        self.assertEqual(self.patch(order, bearer(stranger), street="X").status_code, 404)
        Order.objects.filter(pk=order.pk).update(status="dispatched")
        self.assertEqual(self.patch(order, street="X").status_code, 400)


class CountedOnceTests(AddressPlacesBase):
    def test_export_and_reports(self):
        for city in ("mar del plata", "Mar del plata", "MAR DEL PLATA"):
            self.order(ciudad=city, cp="7600")
        response = self.client.get(f"{API}/orders/export/", {"file_type": "csv"}, **self.auth)
        rows = list(csv.DictReader(io.StringIO(response.content.decode("utf-8-sig")), delimiter=";"))
        self.assertEqual({(row["Localidad"], row["Comuna o partido"]) for row in rows}, {("Mar del Plata", "General Pueyrredón")})

        admin = make_user("admin@example.com", group="admin")
        data = self.client.get(f"{API}/orders/metrics/", **bearer(admin)).data["orders_by_location"]
        self.assertEqual(data["by_city"], [{"city": "Mar del Plata", "count": 3}])
        self.assertEqual(data["by_state"], [{"state": "Buenos Aires", "count": 3}])

    def test_unknown_places_are_also_grouped(self):
        _, cities = place_counts([("Barrio Los Teros", "Buenos Aires"), ("barrio los teros ", "bs as")])
        self.assertEqual([row["count"] for row in cities], [2])
