"""``store_receives_tracking`` del pedido: si al despacharlo la tienda recibe
el seguimiento. Despachar lo usa para no prometer un aviso que no sale
(Empretienda no tiene API)."""

from rest_framework.test import APITestCase

from apps.accounts import teams
from apps.accounts.tests.test_team_permissions import make_owner
from apps.integrations.models import StoreConnection
from apps.orders.models import Address, Order


class StoreReceivesTrackingTests(APITestCase):
    def setUp(self):
        self.owner = make_owner("dueno@example.com")
        self.biz = teams.data_owner(self.owner)
        self.client.force_authenticate(self.owner)

    def _order(self, platform=None, external_id="1"):
        store = None
        if platform:
            store = StoreConnection.objects.create(
                owner=self.biz, platform=platform, external_store_id=f"tienda-{platform}", name="Mi tienda"
            )
        address = Address.objects.create(user=self.biz, recipient_name="Ana", street="Mitre", city="Salta")
        return Order.objects.create(user=self.biz, address=address, store_connection=store, external_id=external_id)

    def _value(self, order):
        response = self.client.get(f"/api/v1/orders/{order.pk}/")
        self.assertEqual(response.status_code, 200)
        return response.data["store_receives_tracking"]

    def test_empretienda_no_recibe_el_seguimiento(self):
        self.assertIs(self._value(self._order(StoreConnection.Platform.EMPRETIENDA)), False)

    def test_tiendanube_si_lo_recibe(self):
        self.assertIs(self._value(self._order(StoreConnection.Platform.TIENDANUBE)), True)

    def test_pedido_sin_tienda_no_aplica(self):
        self.assertIsNone(self._value(self._order()))
