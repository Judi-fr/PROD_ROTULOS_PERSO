"""Despachar y cancelar UN pedido, con su auditoría.

Lo comparten el despacho de a uno (``OrderViewSet.ship``/``cancel``) y las
acciones masivas (``bulk_views``): un pedido despachado desde la carga de
seguimientos o desde el cambio de estado masivo sigue exactamente las mismas
reglas — estado solo hacia adelante, aviso a la tienda (lo hace
``Order.save``) y un ``order.ship``/``order.cancel`` con actor.
"""

from django.db import transaction

from apps.audit.services import record

from .models import Address, Order, OrderStatusEvent

TRACKED_SHIPPING_FIELDS = ("status", "carrier", "tracking_number", "tracking_url")


def catalog_carrier(carrier_name):
    """El transportista del catálogo global (``ManualCarrier``) con ese
    nombre, sin importar mayúsculas, o ``None``."""
    from apps.carriers.models import ManualCarrier

    if not carrier_name:
        return None
    return ManualCarrier.objects.filter(name__iexact=carrier_name.strip(), is_active=True).first()


def status_origin(request):
    """Quién cambia el estado, para el historial del pedido: la persona de
    ``request`` o, sin request, el transportista (los únicos que llaman a
    ``apply_shipping`` sin uno son sus seguimientos, ver apps.carriers)."""
    from apps.accounts.personal_profiles import display_name

    user = getattr(request, "user", None)
    if user is None or not user.is_authenticated:
        return OrderStatusEvent.Origin.CARRIER, ""
    return OrderStatusEvent.Origin.USER, display_name(user) or ""


def apply_shipping(request, order, data):
    """Aplica ``data`` (ya validado por ``OrderShipSerializer``) y audita.

    Transportista y seguimiento cambian solo si vienen en ``data``. Devuelve
    True si algo cambió; si no cambió nada no guarda ni audita (y la tienda
    no recibe un aviso repetido)."""
    previous = {field: getattr(order, field) for field in TRACKED_SHIPPING_FIELDS}
    order.status = data["status"]
    for field in ("carrier", "tracking_number", "tracking_url"):
        if field in data:
            setattr(order, field, data[field].strip())
    # Un transportista del catálogo (ManualCarrier) queda con el nombre del
    # catálogo (no "via cargo" y "Via Cargo" como dos) y, si tiene link de
    # seguimiento, arma la URL sola cuando no vino una.
    catalog = catalog_carrier(order.carrier) if "carrier" in data else None
    if catalog is not None:
        order.carrier = catalog.name
        if order.tracking_number and not order.tracking_url:
            order.tracking_url = catalog.tracking_url_for(order.tracking_number)
    changes = {
        field: {"from": previous[field], "to": getattr(order, field)}
        for field in TRACKED_SHIPPING_FIELDS
        if previous[field] != getattr(order, field)
    }
    if not changes:
        return False

    # La vista registra su propia auditoría con actor (order.ship): se evita
    # el order.status_change sin actor que dejaría Order.save.
    order._skip_status_audit = True
    order._status_origin = status_origin(request)
    order.save(update_fields=[*TRACKED_SHIPPING_FIELDS, "updated_at"])
    record(
        request,
        category="orders",
        action="order.ship",
        target=order,
        target_type="order",
        target_repr=str(order),
        changes=changes,
    )
    return True


def apply_cancel(request, order):
    """Cancela un pedido cancelable y audita. El llamador ya comprobó
    ``order.is_cancellable``."""
    previous_status = order.status
    # Mismo criterio que apply_shipping: esta cancelación SÍ tiene un actor
    # conocido (order.cancel), así que no se deja el rastro sin actor.
    order._skip_status_audit = True
    order._status_origin = status_origin(request)
    order.status = Order.Status.CANCELLED
    order.save(update_fields=["status", "updated_at"])
    record(
        request,
        category="orders",
        action="order.cancel",
        target=order,
        target_type="order",
        target_repr=str(order),
        changes={"status": {"from": previous_status, "to": order.status}},
    )


@transaction.atomic
def correct_status(request, order, status, reason):
    """Vuelve UN pedido a un estado anterior (se marcó por error) y lo audita.

    A la tienda no se le avisa: sus envíos no vuelven atrás. Los cambios
    posteriores al estado corregido quedan anulados en el historial. El llamador
    ya comprobó que ``status`` está en ``order.correctable_statuses``."""
    previous_status = order.status
    later = Order.STATUS_PROGRESS[Order.status_rank(status) + 1:]
    order.status_events.filter(status__in=later).update(voided=True)
    if Order.status_rank(previous_status) > Order.status_rank(order.corrected_from):
        order.corrected_from = previous_status
    order.status = status
    order._skip_status_audit = True
    order._skip_store_notification = True
    order._status_origin = status_origin(request)
    order._status_note = reason
    order.save(update_fields=["status", "corrected_from", "updated_at"])
    record(
        request,
        category="orders",
        action="order.status_correct",
        target=order,
        target_type="order",
        target_repr=str(order),
        changes={"status": {"from": previous_status, "to": status}, "reason": {"from": "", "to": reason}},
    )


# Lo que se puede corregir de la dirección de un pedido (no la etiqueta de la
# agenda ni si es la predeterminada).
CORRECTABLE_ADDRESS_FIELDS = (
    "recipient_name", "street", "number", "city", "department", "state", "postal_code", "country", "reference",
)


@transaction.atomic
def correct_address(request, order, data):
    """Corrige la dirección de UN pedido y lo audita.

    Si la dirección es de la agenda del comercio o la usa otro pedido, este pasa
    a tener su propia copia: corregirlo no cambia los demás. La auditoría dice qué
    datos cambiaron, no cuáles eran: es la dirección de un comprador, y el
    registro no se borra cuando pide que lo olviden."""
    address = order.address
    if address.origin == Address.Origin.OWN or address.orders.exclude(pk=order.pk).exists():
        address.pk = None
        address._state.adding = True
        address.origin = Address.Origin.SHIPMENT
        address.is_default = False
        address.label = ""
    previous = {field: getattr(address, field) for field in CORRECTABLE_ADDRESS_FIELDS}
    for field in CORRECTABLE_ADDRESS_FIELDS:
        if field in data:
            setattr(address, field, data[field])
    address.normalize()
    changed = [field for field in CORRECTABLE_ADDRESS_FIELDS if getattr(address, field) != previous[field]]
    if not changed:
        return
    address.corrected = True
    address.save()
    if order.address_id != address.pk:
        Order.objects.filter(pk=order.pk).update(address=address)
    record(
        request,
        category="orders",
        action="order.address_update",
        target=order,
        target_type="order",
        target_repr=str(order),
        changes={field: {"from": "", "to": "corregido"} for field in changed},
    )
