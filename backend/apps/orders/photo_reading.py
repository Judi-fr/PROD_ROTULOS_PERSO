"""Leer los datos de un envío desde una foto, para cargar un pedido a mano.

El comerciante saca una foto (o una captura) de donde tiene la dirección del
comprador — un papel escrito a mano, una charla de WhatsApp, una nota de venta,
el rótulo de otro transportista — y Claude devuelve quién recibe y adónde va.
**No se crea nada ni se guarda la foto**: los datos vuelven al diálogo "Nuevo
pedido" para que la persona los revise y recién ahí cree el pedido.

Mismo cliente, modelo y manejo de errores que la lectura de rótulos
(``apps.processing.agent``). La respuesta se pide con *structured outputs*,
así que siempre valida contra ``SCHEMA``.

Nunca se leen teléfono, email, DNI ni precios: el rótulo va pegado afuera del
paquete y no los lleva, así que tampoco se los pedimos al modelo.
"""

import base64
import io
import json
import logging

import anthropic
from django.conf import settings
from PIL import Image, ImageOps, UnidentifiedImageError

from apps.processing.agent import AgentError, _client, _error_message

logger = logging.getLogger(__name__)

MAX_UPLOAD_BYTES = 10 * 1024 * 1024
# Lado largo de la imagen que se manda: más que suficiente para leer una
# dirección, y deja el archivo muy por debajo del límite de la API.
MAX_SIDE_PX = 2000
MAX_PIXELS = 40_000_000

# Lo que se le pide al modelo. Todo texto ("" si no está en la imagen), para
# que nunca haya que adivinar si un campo vino o no.
TEXT_FIELDS = (
    "recipient_name",
    "street",
    "number",
    "floor_apartment",
    "city",
    "state",
    "postal_code",
    "reference",
    "description",
)

SCHEMA = {
    "type": "object",
    "additionalProperties": False,
    "required": ["found", *TEXT_FIELDS, "notes"],
    "properties": {
        "found": {
            "type": "boolean",
            "description": "true si la imagen tiene la dirección de destino de un envío.",
        },
        "recipient_name": {"type": "string", "description": "Nombre y apellido de quien recibe."},
        "street": {"type": "string", "description": "Calle o avenida, sin el número."},
        "number": {"type": "string", "description": "Altura de la calle (ej. 1187). Vacío si es 's/n' o no está."},
        "floor_apartment": {"type": "string", "description": "Piso y departamento (ej. '3 B')."},
        "city": {"type": "string", "description": "Localidad o ciudad."},
        "state": {"type": "string", "description": "Provincia, con su nombre completo."},
        "postal_code": {"type": "string", "description": "Código postal (4 dígitos o CPA)."},
        "reference": {"type": "string", "description": "Entre calles, timbre u otra indicación para entregar."},
        "description": {"type": "string", "description": "Qué se envía, si se menciona (ej. '2x Remera')."},
        "notes": {
            "type": "string",
            "description": "Una frase para el comerciante si algo no se leyó bien o hay que revisarlo; vacío si no.",
        },
    },
}

SYSTEM_PROMPT = """Leés los datos de un envío en Argentina a partir de una imagen que sube un comerciante \
para cargar un pedido a mano. La imagen puede ser una foto de un papel escrito a mano, una captura de un \
chat, una nota de venta, un remito o el rótulo de otro transportista.

Devolvé SOLO la dirección de DESTINO (quien recibe), nunca la del remitente ni la del comercio.
- Copiá lo que se ve, corrigiendo solo mayúsculas y espacios. No inventes ni completes datos que no están: \
un campo que no aparece va vacío ("").
- Separá la calle de su número. Piso y departamento van en floor_apartment.
- Si la provincia aparece abreviada (Bs As, CABA, Cba) escribí su nombre completo; si no aparece, dejala \
vacía aunque puedas deducirla de la ciudad.
- Nunca devuelvas teléfonos, emails, DNI, CUIT, precios ni datos de pago, aunque estén en la imagen.
- Si la imagen no tiene una dirección de envío, found=false y los campos vacíos.
- Si hay varias direcciones de destino, tomá la primera y avisalo en notes.
- notes: una frase corta en español para el comerciante cuando algo se lee dudoso; si todo está claro, vacío."""


class PhotoError(Exception):
    """Falla al leer la foto. El mensaje es apto para mostrar al usuario."""


def prepare_image(uploaded):
    """La foto subida -> ``(media_type, base64)`` lista para mandar.

    Se abre con Pillow (lo que no es una imagen se rechaza acá), se endereza
    según el EXIF, se achica y se vuelve a codificar en JPEG: así no viaja el
    EXIF (ubicación, modelo del teléfono) y el archivo queda chico."""
    if uploaded is None:
        raise PhotoError("Elegí una foto.")
    if uploaded.size > MAX_UPLOAD_BYTES:
        raise PhotoError("La foto pesa más de 10 MB. Probá con una más liviana o una captura.")
    try:
        image = Image.open(uploaded)
        if image.width * image.height > MAX_PIXELS:
            raise PhotoError("La foto es demasiado grande. Probá con una de menor resolución.")
        image = ImageOps.exif_transpose(image)
        image = image.convert("RGB")
    except (UnidentifiedImageError, OSError, Image.DecompressionBombError):
        raise PhotoError("No pudimos abrir ese archivo como imagen. Subí una foto o captura (JPG, PNG o WebP).")
    image.thumbnail((MAX_SIDE_PX, MAX_SIDE_PX))
    buffer = io.BytesIO()
    image.save(buffer, format="JPEG", quality=85)
    return "image/jpeg", base64.standard_b64encode(buffer.getvalue()).decode("ascii")


def read_order_photo(uploaded):
    """Lee la foto y devuelve ``{found, fields, notes}``. ``fields`` trae las
    claves del formulario de dirección (``recipient_name``, ``street``,
    ``number``, ``city``, ``postal_code``, ``state``, ``reference``) más
    ``description``. ``PhotoError`` con un mensaje para el usuario."""
    media_type, data = prepare_image(uploaded)
    try:
        client = _client()
    except AgentError as exc:
        raise PhotoError(str(exc)) from exc

    try:
        response = client.beta.messages.create(
            model=settings.ANTHROPIC_MODEL,
            max_tokens=4000,
            thinking={"type": "adaptive"},
            system=SYSTEM_PROMPT,
            output_config={
                "effort": "medium",
                "format": {"type": "json_schema", "schema": SCHEMA},
            },
            # Igual que la lectura de rótulos (ver apps.processing.agent): si un
            # clasificador rechaza, la API reintenta sola con otro modelo.
            betas=["server-side-fallback-2026-07-01"],
            extra_body={"fallbacks": "default"},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": data}},
                        {"type": "text", "text": "Leé los datos del envío de esta imagen."},
                    ],
                }
            ],
        )
    except anthropic.APIError as exc:
        logger.exception("Falló la lectura de la foto de un pedido")
        raise PhotoError(_error_message(exc).replace("al procesar el rótulo", "al leer la foto")) from exc

    if response.stop_reason == "refusal":
        raise PhotoError("No pudimos leer esa imagen. Probá con una foto donde se vea solo la dirección.")
    text = next((block.text for block in response.content if block.type == "text"), None)
    if not text:
        raise PhotoError("No pudimos leer datos en esa imagen. Probá con una foto más nítida.")
    try:
        raw = json.loads(text)
    except ValueError as exc:
        logger.exception("Respuesta ilegible al leer la foto de un pedido")
        raise PhotoError("No pudimos interpretar la lectura de la foto. Probá de nuevo.") from exc

    logger.info(
        "Foto de pedido leída: %s tokens de entrada, %s de salida (request %s)",
        response.usage.input_tokens,
        response.usage.output_tokens,
        getattr(response, "_request_id", ""),
    )
    return to_form(raw)


def to_form(raw):
    """Lo que devolvió el modelo -> lo que llena el formulario."""

    def text(key, limit):
        return str(raw.get(key) or "").strip()[:limit]

    reference_parts = [part for part in (text("floor_apartment", 60), text("reference", 200)) if part]
    fields = {
        "recipient_name": text("recipient_name", 150),
        "street": text("street", 255),
        "number": text("number", 20),
        "city": text("city", 100),
        "postal_code": text("postal_code", 20),
        "state": text("state", 100),
        "reference": " · ".join(reference_parts)[:255],
        "description": text("description", 255),
    }
    found = bool(raw.get("found")) and any(fields[key] for key in ("street", "city", "postal_code"))
    return {"found": found, "fields": fields if found else dict.fromkeys(fields, ""), "notes": text("notes", 300)}
