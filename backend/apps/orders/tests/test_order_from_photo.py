"""Cargar un pedido desde una foto (/orders/from-photo/, "Completar desde una
foto" en Nuevo pedido). Claude se simula: ningún test llama a la API."""

import base64
import io
import json
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

import anthropic
from django.core.cache import cache
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import override_settings
from PIL import Image
from rest_framework.test import APITestCase

from apps.accounts.tests.test_team_permissions import add_employee, bearer, make_owner, make_user
from apps.orders.models import Address, Order

URL = "/api/v1/orders/from-photo/"

READING = {
    "found": True,
    "recipient_name": "Mariela Quiroga",
    "street": "Bolívar",
    "number": "1187",
    "floor_apartment": "3 B",
    "city": "Mar del Plata",
    "state": "Buenos Aires",
    "postal_code": "7600",
    "reference": "Timbre azul",
    "description": "2x Remera",
    "notes": "",
}


def photo(name="foto.jpg", fmt="JPEG", size=(3000, 1500), exif=True):
    image = Image.new("RGB", size, "white")
    buffer = io.BytesIO()
    kwargs = {}
    if exif:
        data = Image.Exif()
        data[0x010F] = "MarcaDelTelefono"  # Make
        kwargs["exif"] = data.tobytes()
    image.save(buffer, format=fmt, **kwargs)
    return SimpleUploadedFile(name, buffer.getvalue(), content_type=f"image/{fmt.lower()}")


def model_reply(payload=None, stop_reason="end_turn"):
    content = [] if payload is None else [SimpleNamespace(type="text", text=json.dumps(payload))]
    return SimpleNamespace(
        stop_reason=stop_reason,
        content=content,
        usage=SimpleNamespace(input_tokens=1200, output_tokens=80),
        _request_id="req_test",
    )


@override_settings(ANTHROPIC_API_KEY="sk-test", ANTHROPIC_MODEL="claude-opus-5-5")
class OrderFromPhotoTests(APITestCase):
    def setUp(self):
        cache.clear()
        self.addCleanup(cache.clear)
        self.owner = make_owner("dueno@example.com")
        self.client_mock = MagicMock()
        patcher = patch("apps.orders.photo_reading._client", return_value=self.client_mock)
        patcher.start()
        self.addCleanup(patcher.stop)

    def post(self, upload=None, user=None):
        data = {} if upload is False else {"photo": upload or photo()}
        return self.client.post(URL, data, format="multipart", **bearer(user or self.owner))

    def sent(self):
        return self.client_mock.beta.messages.create.call_args.kwargs

    def test_devuelve_los_datos_para_el_formulario_sin_crear_nada(self):
        self.client_mock.beta.messages.create.return_value = model_reply(READING)

        response = self.post()

        self.assertEqual(response.status_code, 200, response.content)
        self.assertTrue(response.data["found"])
        fields = response.data["fields"]
        self.assertEqual(fields["recipient_name"], "Mariela Quiroga")
        self.assertEqual((fields["street"], fields["number"]), ("Bolívar", "1187"))
        self.assertEqual((fields["city"], fields["postal_code"], fields["state"]), ("Mar del Plata", "7600", "Buenos Aires"))
        self.assertEqual(fields["reference"], "3 B · Timbre azul")
        self.assertEqual(fields["description"], "2x Remera")
        self.assertFalse(Order.objects.exists())
        self.assertFalse(Address.objects.exists())

    def test_la_foto_viaja_achicada_en_jpeg_y_sin_exif(self):
        self.client_mock.beta.messages.create.return_value = model_reply(READING)

        self.post(photo("captura.png", fmt="PNG"))

        kwargs = self.sent()
        self.assertEqual(kwargs["model"], "claude-opus-5-5")
        self.assertEqual(kwargs["output_config"]["format"]["type"], "json_schema")
        image_block = kwargs["messages"][0]["content"][0]
        self.assertEqual(image_block["source"]["media_type"], "image/jpeg")
        sent = Image.open(io.BytesIO(base64.b64decode(image_block["source"]["data"])))
        self.assertEqual(sent.format, "JPEG")
        self.assertLessEqual(max(sent.size), 2000)
        self.assertEqual(len(sent.getexif()), 0)

    def test_nunca_pide_telefono_email_ni_dni(self):
        self.client_mock.beta.messages.create.return_value = model_reply(READING)

        self.post()

        properties = self.sent()["output_config"]["format"]["schema"]["properties"]
        for forbidden in ("phone", "email", "dni", "document", "price"):
            self.assertFalse(any(forbidden in key for key in properties), forbidden)

    def test_sin_direccion_found_false_y_campos_vacios(self):
        reading = dict(READING, found=False)
        self.client_mock.beta.messages.create.return_value = model_reply(reading)

        response = self.post()

        self.assertEqual(response.status_code, 200)
        self.assertFalse(response.data["found"])
        self.assertTrue(all(value == "" for value in response.data["fields"].values()))

    def test_un_archivo_que_no_es_imagen_400_sin_llamar_al_modelo(self):
        upload = SimpleUploadedFile("pedido.pdf", b"%PDF-1.4 no es una imagen", content_type="application/pdf")

        response = self.post(upload)

        self.assertEqual(response.status_code, 400)
        self.assertIn("imagen", response.data["detail"])
        self.client_mock.beta.messages.create.assert_not_called()

    def test_sin_foto_400(self):
        response = self.post(False)

        self.assertEqual(response.status_code, 400)
        self.assertEqual(response.data["detail"], "Elegí una foto.")

    def test_rechazo_del_modelo_400_con_mensaje(self):
        self.client_mock.beta.messages.create.return_value = model_reply(None, stop_reason="refusal")

        response = self.post()

        self.assertEqual(response.status_code, 400)
        self.assertIn("No pudimos leer", response.data["detail"])

    def test_sin_saldo_en_anthropic_lo_dice_claro(self):
        request = MagicMock()
        error = anthropic.BadRequestError(
            "Your credit balance is too low", response=MagicMock(status_code=400, request=request), body=None
        )
        self.client_mock.beta.messages.create.side_effect = error

        response = self.post()

        self.assertEqual(response.status_code, 400)
        self.assertIn("sin saldo", response.data["detail"])

    def test_sin_clave_de_anthropic_400(self):
        with patch("apps.orders.photo_reading._client", side_effect=__import__(
            "apps.processing.agent", fromlist=["AgentError"]
        ).AgentError("Falta configurar ANTHROPIC_API_KEY.")):
            response = self.post()

        self.assertEqual(response.status_code, 400)
        self.assertIn("ANTHROPIC_API_KEY", response.data["detail"])

    def test_sin_sesion_401(self):
        response = self.client.post(URL, {"photo": photo()}, format="multipart")

        self.assertEqual(response.status_code, 401)

    def test_sin_comercio_403(self):
        lonely = make_user("solo@example.com")

        response = self.post(user=lonely)

        self.assertEqual(response.status_code, 403)
        self.client_mock.beta.messages.create.assert_not_called()

    def test_empleado_sin_acceso_a_cargar_pedidos_403(self):
        employee, _ = add_employee(self.owner, "deposito@example.com", accesses=("orders.view",))

        response = self.post(user=employee)

        self.assertEqual(response.status_code, 403)

    def test_tiene_su_propio_limite(self):
        from apps.orders.photo_views import OrderPhotoThrottle

        self.client_mock.beta.messages.create.return_value = model_reply(READING)

        with patch.object(OrderPhotoThrottle, "rate", "2/min", create=True):
            codes = [self.post().status_code for _ in range(3)]

        self.assertEqual(codes, [200, 200, 429])
