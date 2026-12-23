"""POST /api/v1/orders/<id>/correct-status/: volver atrás un pedido marcado por error."""

from rest_framework.test import APITestCase

from apps.accounts import teams
from apps.accounts.tests.test_team_permissions import add_employee, bearer, make_owner, make_user
from apps.audit.models import AuditLog
from apps.carriers.models import CarrierAccount, CarrierShipment
from apps.integrations.models import IntegrationEvent, StoreConnection
from apps.integrations.providers.base import NormalizedOrder
from apps.orders.ingestion import upsert_store_order
from apps.orders.models import Address, Order
from apps.orders.public_tracking import tracking_token

API = "/api/v1"


class CorrectStatusBase(APITestCase):
    def setUp(self):
        self.owner = make_owner("duena@example.com")
        self.biz = teams.data_owner(self.owner)
        self.auth = bearer(self.owner)
        self.address = Address.objects.create(user=self.biz, recipient_name="Ana", street="Mitre", city="Rosario")

    def order(self, *statuses, **data):
        order = Order.objects.create(user=self.biz, address=self.address, **data)
        for status in statuses:
            order.status = status
            order.save()
        return order

    def correct(self, order, status="dispatched", reason="Lo marqué sin querer", auth=None):
        return self.client.post(
            f"{API}/orders/{order.pk}/correct-status/", {"status": status, "reason": reason}, format="json",
            **(auth or self.auth),
        )


class CorrectStatusTests(CorrectStatusBase):
    def test_goes_back_and_says_who_and_why(self):
        order = self.order("dispatched", "delivered")
        response = self.correct(order)
        self.assertEqual(response.status_code, 200, response.data)
        self.assertEqual(response.data["status"], "dispatched")
        self.assertEqual(
            [(event["status"], event["voided"]) for event in response.data["status_events"]],
            [("created", False), ("dispatched", False), ("delivered", True), ("dispatched", False)],
        )
        last = response.data["status_events"][-1]
        self.assertEqual((last["note"], last["origin"]), ("Lo marqué sin querer", "user"))
        log = AuditLog.objects.get(action="order.status_correct")
        self.assertEqual((log.actor, log.changes["status"]), (self.owner, {"from": "delivered", "to": "dispatched"}))
        self.assertEqual(log.changes["reason"]["to"], "Lo marqué sin querer")
        # Y desde ahí sigue su camino normal.
        shipped = self.client.post(f"{API}/orders/{order.pk}/ship/", {"status": "delivered"}, format="json", **self.auth)
        self.assertEqual(shipped.data["status"], "delivered")
        self.assertEqual(shipped.data["status_events"][-1]["note"], "")

    def test_only_backwards_and_with_a_reason(self):
        order = self.order("dispatched")
        for status in ("dispatched", "delivered", "cancelled", "nada"):
            self.assertEqual(self.correct(order, status).status_code, 400, status)
        for reason in ("", "   "):
            self.assertIn("reason", self.correct(order, "created", reason).data)
        self.assertEqual(self.correct(self.order("cancelled"), "created").status_code, 400)
        order.refresh_from_db()
        self.assertEqual(order.status, "dispatched")

    def test_a_carrier_shipment_decides_its_own_status(self):
        order = self.order("delivered")
        account = CarrierAccount.objects.create(owner=self.biz, carrier="oca")
        shipment = CarrierShipment.objects.create(order=order, account=account, tracking_number="1")
        response = self.correct(order)
        self.assertEqual(response.status_code, 400)
        self.assertIn("transportista", str(response.data))
        CarrierShipment.objects.filter(pk=shipment.pk).update(status="cancelled")
        self.assertEqual(self.correct(order).status_code, 200)

    def test_needs_dispatch_access_and_the_same_business(self):
        order = self.order("delivered")
        employee, _ = add_employee(self.owner, "empleado@example.com", accesses=["orders.view"])
        self.assertEqual(self.correct(order, auth=bearer(employee)).status_code, 403)
        self.assertEqual(self.correct(order, auth=bearer(make_owner("otra@example.com"))).status_code, 404)

    def test_reports_and_the_public_page_forget_the_mistake(self):
        order = self.order("delivered")
        self.correct(order, "created")
        stats = self.client.get(f"{API}/orders/stats/", **self.auth).data
        self.assertEqual((stats["dispatch"]["shipped"], stats["carriers"]), (0, []))
        week = self.client.get(f"{API}/orders/summary/", **self.auth).data["week"]
        self.assertEqual(sum(day["dispatched"] for day in week), 0)
        public = self.client.get(f"{API}/tracking/{tracking_token(order)}/").data
        self.assertEqual([event["status"] for event in public["events"]], ["created"])
        admin = make_user("admin@example.com", group="admin")
        metrics = self.client.get(f"{API}/orders/metrics/", **bearer(admin)).data
        self.assertNotIn("delivered", str(metrics["avg_time_between_statuses"]))


class StoreOrderTests(CorrectStatusBase):
    def setUp(self):
        super().setUp()
        self.store = StoreConnection.objects.create(
            platform="tiendanube", external_store_id="1", owner=self.biz, status="active"
        )

    def incoming(self, status):
        # Sin fecha: siempre se toma como más nuevo.
        return upsert_store_order(self.store, NormalizedOrder(external_id="9", recipient_name="Ana", status=status))[0]

    def test_the_store_is_not_told_and_does_not_undo_it(self):
        order = self.incoming("delivered")
        IntegrationEvent.objects.all().delete()
        self.assertEqual(self.correct(order, "created").status_code, 200)
        self.assertFalse(IntegrationEvent.objects.exists())
        self.assertEqual(self.incoming("delivered").status, "created")
        self.assertEqual(self.incoming("cancelled").status, "cancelled")

    def test_what_the_store_reports_later_still_counts(self):
        order = self.incoming("dispatched")
        self.correct(order, "created")
        self.assertEqual(self.incoming("dispatched").status, "created")
        self.assertEqual(self.incoming("delivered").status, "delivered")
