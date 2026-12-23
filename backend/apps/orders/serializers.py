"""Serializers de direcciones y pedidos del usuario autenticado."""

from rest_framework import serializers

from apps.accounts.teams import contact_email as owner_contact_email
from apps.accounts.teams import data_owner
from apps.common import geo
from apps.integrations.providers import get_provider

from .models import Address, ImportMapping, Order, OrderImport, OrderStatusEvent
from .public_tracking import public_tracking_url


class AddressSerializer(serializers.ModelSerializer):
    class Meta:
        model = Address
        fields = [
            "id",
            "label",
            "recipient_name",
            "street",
            "number",
            "city",
            "state",
            "department",
            "postal_code",
            "country",
            "reference",
            "is_default",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["id", "created_at", "updated_at"]

    def validate(self, attrs):
        # Solo lo imposible (ver apps.common.geo): lo dudoso lo pregunta la
        # pantalla con /geo/check/. Y solo si se está cambiando el código o la
        # provincia: marcar como predeterminada una vieja no lo exige.
        if "postal_code" in attrs or "state" in attrs:
            def current(name):
                return attrs.get(name, getattr(self.instance, name, ""))

            if geo.is_argentina(current("country")):
                error = geo.postal_code_error(current("postal_code"), current("state"))
                if error:
                    raise serializers.ValidationError({"postal_code": error})
        if "city" in attrs and "department" not in attrs:
            attrs["department"] = ""  # era de la localidad anterior
        return attrs


class OrderAddressSerializer(AddressSerializer):
    """La dirección de un pedido, con lo que hay que revisarle."""

    issue = serializers.SerializerMethodField()

    class Meta(AddressSerializer.Meta):
        fields = [*AddressSerializer.Meta.fields, "issue"]

    def get_issue(self, address):
        return geo.address_issue(address)


class OrderStatusEventSerializer(serializers.ModelSerializer):
    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = OrderStatusEvent
        fields = ["status", "status_label", "origin", "actor_name", "note", "voided", "created_at"]


class OrderSerializer(serializers.ModelSerializer):
    """Lectura y creación de pedidos propios.

    El cliente elige una de sus direcciones y una descripción opcional; el
    estado y los datos de tracking los controla el backend (o, mientras no
    haya integración con el courier, el admin a mano) — no son campos que
    el cliente pueda escribir directamente. El único cambio de estado que
    el cliente puede disparar es cancelar (ver ``OrderViewSet.cancel``).
    """

    address = OrderAddressSerializer(read_only=True)
    address_id = serializers.PrimaryKeyRelatedField(
        queryset=Address.objects.none(), source="address", write_only=True
    )
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    is_cancellable = serializers.BooleanField(read_only=True)
    is_shippable = serializers.BooleanField(read_only=True)
    correctable_statuses = serializers.ListField(child=serializers.CharField(), read_only=True)
    status_events = OrderStatusEventSerializer(many=True, read_only=True)
    store_platform = serializers.CharField(source="store_connection.platform", read_only=True, default=None)
    store_name = serializers.CharField(source="store_connection.name", read_only=True, default=None)
    # Si al despacharlo la tienda recibe el estado y el seguimiento (Empretienda
    # no tiene API: se carga a mano en su panel). ``None`` = pedido sin tienda.
    store_receives_tracking = serializers.SerializerMethodField()
    # El link de seguimiento para mandarle al comprador ("Copiar link de
    # seguimiento" en Mis pedidos): el mismo que lleva el QR del rótulo.
    public_tracking_url = serializers.SerializerMethodField()

    def get_store_receives_tracking(self, order):
        connection = order.store_connection
        if connection is None:
            return None
        try:
            provider = get_provider(connection.platform)
        except ValueError:
            return False
        return provider.fulfillment_status_for(Order.Status.DISPATCHED) is not None

    # Si cancelarlo acá también lo cancela en la tienda (Tiendanube, 2026-12-02):
    # el diálogo de "Cancelar pedido" lo avisa. ``None`` = pedido sin tienda.
    store_receives_cancel = serializers.SerializerMethodField()

    def get_store_receives_cancel(self, order):
        connection = order.store_connection
        if connection is None:
            return None
        try:
            return bool(get_provider(connection.platform).supports_cancel_push)
        except ValueError:
            return False

    def get_public_tracking_url(self, order):
        return public_tracking_url(order) if order.pk else None

    class Meta:
        model = Order
        fields = [
            "id",
            "address",
            "address_id",
            "description",
            "status",
            "status_label",
            "is_cancellable",
            "is_shippable",
            "correctable_statuses",
            "carrier",
            "tracking_number",
            "tracking_url",
            "external_id",
            "source",
            "store_connection",
            "store_platform",
            "store_name",
            "store_receives_tracking",
            "store_receives_cancel",
            "external_number",
            "contact_email",
            "contact_phone",
            "shipping_option",
            "package_count",
            "total_weight_kg",
            "items",
            "status_events",
            "labels_printed_at",
            "is_sample",
            "public_tracking_url",
            "created_at",
            "updated_at",
        ]
        read_only_fields = [
            "id",
            "is_sample",
            "status",
            "carrier",
            "tracking_number",
            "tracking_url",
            "external_id",
            "source",
            "store_connection",
            "external_number",
            "contact_email",
            "contact_phone",
            "shipping_option",
            "package_count",
            "total_weight_kg",
            "items",
            "labels_printed_at",
            "created_at",
            "updated_at",
        ]

    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        request = self.context.get("request")
        if request is not None and request.user and request.user.is_authenticated:
            # Un usuario solo puede asignar a un pedido una dirección PROPIA.
            self.fields["address_id"].queryset = Address.objects.filter(user=data_owner(request.user))


class OrderShipSerializer(serializers.Serializer):
    """Despacho / seguimiento de un pedido propio (``OrderViewSet.ship``).

    El estado solo avanza (``Order.STATUS_PROGRESS``); repetir el estado
    actual sirve para cargar o corregir el tracking sin cambiarlo.
    Transportista y tracking se actualizan solo si vienen en el body.
    """

    status = serializers.ChoiceField(
        choices=[
            (Order.Status.DISPATCHED, Order.Status.DISPATCHED.label),
            (Order.Status.IN_TRANSIT, Order.Status.IN_TRANSIT.label),
            (Order.Status.DELIVERED, Order.Status.DELIVERED.label),
        ]
    )
    carrier = serializers.CharField(max_length=100, required=False, allow_blank=True)
    tracking_number = serializers.CharField(max_length=100, required=False, allow_blank=True)
    tracking_url = serializers.URLField(max_length=200, required=False, allow_blank=True)

    def validate(self, attrs):
        order = self.context["order"]
        if not order.is_shippable:
            raise serializers.ValidationError(
                {"status": f"El pedido está «{order.get_status_display()}»: ya no se puede actualizar su envío."}
            )
        if Order.status_rank(attrs["status"]) < Order.status_rank(order.status):
            raise serializers.ValidationError(
                {"status": f"El pedido ya está «{order.get_status_display()}»: el estado del envío solo puede avanzar."}
            )
        return attrs


class OrderStatusCorrectionSerializer(serializers.Serializer):
    """"Corregir estado" (``OrderViewSet.correct_status``): solo hacia atrás."""

    status = serializers.ChoiceField(choices=Order.Status.choices)
    reason = serializers.CharField(
        max_length=200,
        error_messages={"required": "Escribí el motivo.", "blank": "Escribí el motivo."},
    )

    def validate(self, attrs):
        order = self.context["order"]
        if order.status == Order.Status.CANCELLED:
            raise serializers.ValidationError({"status": "Un pedido cancelado no se puede volver atrás."})
        if attrs["status"] not in order.correctable_statuses:
            raise serializers.ValidationError(
                {"status": f"El pedido está «{order.get_status_display()}»: elegí un estado anterior."}
            )
        shipment = order.carrier_shipments.exclude(status="cancelled").first()
        if shipment is not None:
            raise serializers.ValidationError(
                {"status": f"Este pedido tiene un envío de {order.carrier or 'un transportista'}: su estado lo informa el transportista."}
            )
        return attrs


class AdminOrderSerializer(serializers.ModelSerializer):
    """Lectura de pedidos de TODOS los usuarios para el panel admin
    (``orders.view_all``). Solo lectura: el admin no crea ni cancela
    pedidos ajenos desde acá (ver ``AdminOrderListView``)."""

    # El mail de la persona dueña del comercio (los datos cuelgan de su
    # usuario de datos, que no es una persona).
    user_email = serializers.SerializerMethodField()
    address = AddressSerializer(read_only=True)
    status_label = serializers.CharField(source="get_status_display", read_only=True)
    last_event = serializers.SerializerMethodField()
    store_platform = serializers.CharField(source="store_connection.platform", read_only=True, default=None)
    store_name = serializers.CharField(source="store_connection.name", read_only=True, default=None)

    class Meta:
        model = Order
        fields = [
            "id",
            "user",
            "user_email",
            "address",
            "description",
            "status",
            "status_label",
            "carrier",
            "tracking_number",
            "tracking_url",
            "external_id",
            "source",
            "store_connection",
            "store_platform",
            "store_name",
            "external_number",
            "contact_email",
            "contact_phone",
            "shipping_option",
            "package_count",
            "total_weight_kg",
            "items",
            "last_event",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields

    def get_user_email(self, obj):
        return owner_contact_email(getattr(obj, "user", None)) or None

    def get_last_event(self, obj):
        # ``status_events`` viene prefetched y ordenado ascendente (Meta.ordering
        # de OrderStatusEvent): el último elemento es el evento más reciente,
        # sin disparar una query extra por pedido.
        events = list(obj.status_events.all())
        if not events:
            return None
        last = events[-1]
        return {
            "status": last.status,
            "status_label": last.get_status_display(),
            "created_at": last.created_at,
        }


class OrderImportSerializer(serializers.ModelSerializer):
    """Solo lectura: un ``OrderImport`` lo crea/completa el flujo de subir
    -> mapear -> confirmar (``import_views``), acá solo se expone su
    estado y contadores."""

    status_label = serializers.CharField(source="get_status_display", read_only=True)

    class Meta:
        model = OrderImport
        fields = [
            "id",
            "original_filename",
            "status",
            "status_label",
            "total_rows",
            "imported_count",
            "skipped_count",
            "error_count",
            "errors",
            "mapping",
            "created_at",
            "updated_at",
        ]
        read_only_fields = fields


class ImportMappingSerializer(serializers.ModelSerializer):
    """CRUD de las plantillas de mapeo propias del usuario (story 22)."""

    class Meta:
        model = ImportMapping
        fields = ["id", "name", "mapping", "created_at"]
        read_only_fields = ["id", "created_at"]
