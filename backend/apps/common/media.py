"""Archivos subidos y generados (``MEDIA``) cuando viven en S3.

Hay dos maneras de desplegar la app y cada una guarda los archivos distinto:

- **docker-compose + Caddy** (``docker-compose.prod.yml``): disco local en un
  volumen, y Caddy sirve directo las carpetas públicas de ``/media/``.
- **ECS**: el disco de cada tarea se borra al reemplazarla (en cada deploy o
  reinicio), así que ahí los archivos van a un bucket S3 PRIVADO
  (``MEDIA_S3_BUCKET``) y no hay Caddy. Hasta 2026-12-09 se guardaban en ese
  disco efímero y ``/media/`` no tenía quién lo sirviera: se perdieron logos,
  fotos de perfil, imágenes de plantillas y PDF, y las miniaturas de
  "Mis plantillas" salían rotas.

Con S3 el bucket queda cerrado al público y el navegador sigue pidiendo
``/media/<archivo>`` al mismo dominio: ``MediaS3Storage.url`` devuelve esa ruta
y ``public_media`` la sirve, pero solo para las carpetas públicas — las mismas
que el Caddyfile (``PUBLIC_MEDIA_PREFIXES``, un test las compara). Lo privado
(PDF de lotes, rótulos que pide la tienda, fotos de rótulos, planillas) sale
únicamente por las vistas de la API que piden sesión o un token firmado, que lo
leen con ``storage.open`` igual que del disco.
"""

from __future__ import annotations

import logging
import mimetypes
from posixpath import normpath

from django.conf import settings
from django.core.files.storage import default_storage
from django.http import FileResponse, Http404
from django.utils.encoding import filepath_to_uri
from django.views.decorators.http import require_safe
from storages.backends.s3 import S3Storage

logger = logging.getLogger(__name__)

# Lo que el frontend muestra con <img src>: logos, fotos de perfil, miniaturas e
# imágenes de plantillas. Todas con nombres al azar o de ejemplo, sin datos de
# compradores. Una carpeta nueva de ``upload_to`` queda cerrada hasta sumarla
# acá Y al Caddyfile — nunca una con datos de compradores.
PUBLIC_MEDIA_PREFIXES = (
    "store_logos/",
    "accounts/logos/",
    "accounts/avatars/",
    "labels/templates/",
    "labels/logos/",
    "labels/images/",
    "labels/thumbs/",
)

# Cuánto puede guardar el navegador una imagen pública. Corto a propósito: la
# miniatura de una plantilla editada se regenera con el mismo nombre.
PUBLIC_MEDIA_MAX_AGE_SECONDS = 300


def is_public_media(name: str) -> bool:
    """Si ``name`` (relativo a MEDIA) está en una carpeta pública. Rechaza
    cualquier intento de salir de la carpeta con ``..``."""
    if not name or name.startswith("/") or "\\" in name:
        return False
    if normpath(name) != name.rstrip("/") or ".." in name.split("/"):
        return False
    return name.startswith(PUBLIC_MEDIA_PREFIXES)


class MediaS3Storage(S3Storage):
    """S3 privado cuyo ``url()`` es ``/media/<archivo>`` en el mismo dominio
    (lo sirve ``public_media``), nunca un link al bucket. Así el bucket no
    necesita acceso público ni CORS, y el frontend no cambia."""

    def url(self, name, parameters=None, expire=None, http_method=None):
        return f"{settings.MEDIA_URL}{filepath_to_uri(name or '')}"


@require_safe
def public_media(request, path):
    """GET /media/<path> — las imágenes públicas cuando los archivos están en S3
    (``MEDIA_SERVE_PUBLIC``). Fuera de las carpetas públicas, o sin esa
    opción, 404: es lo que contesta Caddy en el otro despliegue."""
    if not settings.MEDIA_SERVE_PUBLIC or not is_public_media(path):
        raise Http404
    try:
        handle = default_storage.open(path, "rb")
    except FileNotFoundError:
        raise Http404
    except Exception:
        logger.exception("No se pudo leer %s del almacenamiento de archivos.", path)
        raise Http404
    content_type = mimetypes.guess_type(path)[0] or "application/octet-stream"
    response = FileResponse(handle, content_type=content_type)
    response["Cache-Control"] = f"public, max-age={PUBLIC_MEDIA_MAX_AGE_SECONDS}"
    response["X-Content-Type-Options"] = "nosniff"
    return response
