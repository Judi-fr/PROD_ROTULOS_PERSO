"""Opciones y control de direcciones argentinas, para los formularios
(``renderAddressFields`` de utils.js y los domicilios de origen).

Provincias y localidades salen de ``apps.common.geo`` (datos guardados). Las
calles son más de 200.000: se le preguntan a Georef, el servicio público del
Estado, y son solo una ayuda para escribir — si no contesta, no hay sugerencias
y la dirección se carga igual.
"""

import hashlib
import logging

import requests
from django.conf import settings
from django.core.cache import cache
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import UserRateThrottle
from rest_framework.views import APIView

from apps.common import geo
from apps.common.text import fold

logger = logging.getLogger(__name__)

STREETS_MIN_LETTERS = 3
STREETS_LIMIT = 10
STREETS_CACHE_SECONDS = 24 * 60 * 60
STREETS_FAILURE_CACHE_SECONDS = 60
_FAILURE_KEY = "geo-streets-down"

_SMALL_WORDS = {"de", "del", "la", "las", "los", "el", "y", "e"}


class GeoStreetsThrottle(UserRateThrottle):
    scope = "geo_streets"


def pretty_street(name):
    """"AV RAUL SCALABRINI ORTIZ" → "Av Raul Scalabrini Ortiz"."""
    words = str(name or "").lower().split()
    return " ".join(
        word if index and word in _SMALL_WORDS else word[:1].upper() + word[1:] for index, word in enumerate(words)
    )


def search_streets(province, department, query):
    """Hasta ``STREETS_LIMIT`` nombres de calle, o ``[]`` si Georef no responde."""
    params = {
        "provincia": geo.province_name(province), "nombre": query, "campos": "nombre",
        "max": STREETS_LIMIT * 3,
    }
    if department:
        params["departamento"] = department
    key = "geo-streets-" + hashlib.sha256(
        "|".join([province, geo.place_key(department), fold(query)]).encode()
    ).hexdigest()
    names = cache.get(key)
    if names is not None:
        return names
    if cache.get(_FAILURE_KEY):
        return []
    try:
        response = requests.get(
            f"{settings.GEOREF_API_BASE}/calles", params=params, timeout=settings.GEOREF_TIMEOUT_SECONDS
        )
        response.raise_for_status()
        rows = response.json()["calles"]
        names = list(dict.fromkeys(pretty_street(row["nombre"]) for row in rows))[:STREETS_LIMIT]
    except (requests.RequestException, ValueError, KeyError, TypeError) as error:
        logger.warning("Georef no devolvió calles: %s", type(error).__name__)
        # Un rato sin insistir: escribir una calle no puede esperar en cada letra.
        cache.set(_FAILURE_KEY, True, STREETS_FAILURE_CACHE_SECONDS)
        return []
    cache.set(key, names, STREETS_CACHE_SECONDS)
    return names


class GeoProvincesView(APIView):
    """GET /api/v1/geo/provinces/"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        return Response({"provinces": geo.provinces()})


class GeoLocalitiesView(APIView):
    """GET /api/v1/geo/localities/?state=<provincia, como esté escrita>"""

    permission_classes = [IsAuthenticated]

    def get(self, request):
        code = geo.province_code(request.query_params.get("state"))
        return Response({"localities": geo.localities(code)})


class GeoStreetsView(APIView):
    """GET /api/v1/geo/streets/?state=&department=&q="""

    permission_classes = [IsAuthenticated]
    throttle_classes = [GeoStreetsThrottle]

    def get(self, request):
        params = request.query_params
        code = geo.province_code(params.get("state"))
        query = " ".join((params.get("q") or "").split())[:80]
        if not code or len(query) < STREETS_MIN_LETTERS:
            return Response({"streets": []})
        return Response({"streets": search_streets(code, (params.get("department") or "")[:100], query)})


class GeoCheckView(APIView):
    """POST /api/v1/geo/check/ ``{city, state, department, postal_code, country}``

    ``{address, errors, warnings}``: la dirección con los nombres oficiales, lo
    que no se puede guardar y lo que conviene confirmar. No guarda nada."""

    permission_classes = [IsAuthenticated]

    def post(self, request):
        fields = ("city", "state", "department", "postal_code", "country")
        return Response(geo.check_address({field: str(request.data.get(field) or "")[:100] for field in fields}))
