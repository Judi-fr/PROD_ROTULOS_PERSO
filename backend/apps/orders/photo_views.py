"""POST /api/v1/orders/from-photo/ — "Completar desde una foto" en Nuevo pedido.

Multipart ``photo``. Devuelve ``{found, fields, notes}`` (``photo_reading``):
los datos del envío para revisar en el formulario. No crea el pedido ni guarda
la foto. Cada llamada se paga, así que tiene sus propios límites, por minuto y
por día (como la lectura de rótulos, ``apps.processing.views``)."""

from rest_framework import status
from rest_framework.parsers import MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.accounts.role_permissions import HasRolePermission

from .photo_reading import PhotoError, read_order_photo


class OrderPhotoThrottle(UserRateThrottle):
    scope = "order_photo"


class OrderPhotoDailyThrottle(UserRateThrottle):
    scope = "order_photo_daily"


class OrderFromPhotoView(APIView):
    parser_classes = [MultiPartParser]
    throttle_classes = [OrderPhotoThrottle, OrderPhotoDailyThrottle]

    def get_permissions(self):
        # El mismo permiso que crear el pedido en ese diálogo.
        return [IsAuthenticated(), HasRolePermission("orders.create")]

    def post(self, request):
        try:
            result = read_order_photo(request.FILES.get("photo"))
        except PhotoError as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(result)
