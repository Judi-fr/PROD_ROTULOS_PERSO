"""Archivos en S3 (``apps/common/media.py``): el bucket es privado, el
navegador pide ``/media/`` al mismo dominio y solo salen las carpetas públicas,
las mismas que sirve Caddy en el otro despliegue."""

import re
import shutil
import tempfile
from io import StringIO
from pathlib import Path
from unittest.mock import patch

import boto3
from django.conf import settings
from django.contrib.auth import get_user_model
from django.core.files.base import ContentFile
from django.core.files.storage import default_storage
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase, override_settings
from moto import mock_aws

from apps.common.media import PUBLIC_MEDIA_PREFIXES, MediaS3Storage, is_public_media

BUCKET = "rotulos-media-prueba"
S3_STORAGES = {
    "default": {
        "BACKEND": "apps.common.media.MediaS3Storage",
        "OPTIONS": {
            "bucket_name": BUCKET,
            "region_name": "us-east-2",
            "location": "media",
            "file_overwrite": False,
            "default_acl": None,
            "querystring_auth": False,
        },
    },
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
MEMORY_STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.InMemoryStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
FAKE_AWS_ENV = {
    "AWS_ACCESS_KEY_ID": "prueba",
    "AWS_SECRET_ACCESS_KEY": "prueba",
    "AWS_SESSION_TOKEN": "prueba",
    "AWS_DEFAULT_REGION": "us-east-2",
}


class PublicPrefixesTests(SimpleTestCase):
    def test_public_and_private_names(self):
        self.assertTrue(is_public_media("labels/templates/plantilla-3.png"))
        self.assertTrue(is_public_media("store_logos/2026/12/abc.png"))
        for name in (
            "documents/2026/12/rotulos-1-abc.pdf",
            "store_labels/2026/12/x.pdf",
            "rotulos/abc.png",
            "orders/imports/2026/12/planilla.xlsx",
            "labels/templates/../../documents/x.pdf",
            "/labels/templates/x.png",
            "labels\\templates\\x.png",
            "",
        ):
            self.assertFalse(is_public_media(name), name)

    def test_same_folders_as_the_caddyfile(self):
        caddyfile = (Path(settings.BASE_DIR).parent / "Caddyfile").read_text(encoding="utf-8")
        line = re.search(r"@public_media path (.+)", caddyfile).group(1)
        caddy = sorted(item.removeprefix("/media/").removesuffix("*") for item in line.split())
        self.assertEqual(caddy, sorted(PUBLIC_MEDIA_PREFIXES))


@mock_aws
@patch.dict("os.environ", FAKE_AWS_ENV)
class MediaS3StorageTests(SimpleTestCase):
    def setUp(self):
        boto3.client("s3", region_name="us-east-2").create_bucket(
            Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "us-east-2"}
        )
        self.storage = MediaS3Storage(**S3_STORAGES["default"]["OPTIONS"])

    def test_url_is_the_same_domain_never_the_bucket(self):
        name = self.storage.save("labels/templates/plantilla-1.png", ContentFile(b"png"))
        self.assertEqual(self.storage.url(name), "/media/labels/templates/plantilla-1.png")

    def test_files_live_in_the_bucket_under_the_prefix(self):
        self.storage.save("store_logos/2026/12/logo.png", ContentFile(b"png"))
        keys = [item["Key"] for item in boto3.client("s3").list_objects_v2(Bucket=BUCKET)["Contents"]]
        self.assertEqual(keys, ["media/store_logos/2026/12/logo.png"])

    def test_two_logos_with_the_same_name_do_not_overwrite_each_other(self):
        first = self.storage.save("store_logos/2026/12/logo.png", ContentFile(b"del comercio A"))
        second = self.storage.save("store_logos/2026/12/logo.png", ContentFile(b"del comercio B"))
        self.assertNotEqual(first, second)
        with self.storage.open(first) as handle:
            self.assertEqual(handle.read(), b"del comercio A")

    def test_a_missing_file_is_file_not_found(self):
        self.assertFalse(self.storage.exists("labels/templates/no-esta.png"))
        with self.assertRaises(FileNotFoundError):
            self.storage.open("labels/templates/no-esta.png").read()


@override_settings(MEDIA_SERVE_PUBLIC=True, STORAGES=MEMORY_STORAGES)
class PublicMediaViewTests(SimpleTestCase):
    def test_serves_a_public_image(self):
        name = default_storage.save("labels/templates/plantilla-9.png", ContentFile(b"\x89PNG"))
        response = self.client.get(f"/media/{name}")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response["Content-Type"], "image/png")
        self.assertIn("max-age=", response["Cache-Control"])
        self.assertEqual(b"".join(response.streaming_content), b"\x89PNG")

    def test_private_folders_are_404_even_if_the_file_exists(self):
        for name in ("documents/2026/12/rotulos-1-abc.pdf", "rotulos/foto.png", "store_labels/2026/12/x.pdf"):
            default_storage.save(name, ContentFile(b"datos de compradores"))
            self.assertEqual(self.client.get(f"/media/{name}").status_code, 404, name)

    def test_missing_and_traversal_are_404(self):
        self.assertEqual(self.client.get("/media/labels/templates/no-esta.png").status_code, 404)
        self.assertEqual(self.client.get("/media/labels/templates/../../documents/x.pdf").status_code, 404)

    def test_only_get_and_head(self):
        self.assertEqual(self.client.post("/media/labels/templates/x.png").status_code, 405)

    @override_settings(MEDIA_SERVE_PUBLIC=False)
    def test_off_when_disk_and_caddy_serve_media(self):
        name = default_storage.save("labels/templates/plantilla-9.png", ContentFile(b"\x89PNG"))
        self.assertEqual(self.client.get(f"/media/{name}").status_code, 404)


@mock_aws
@patch.dict("os.environ", FAKE_AWS_ENV)
@override_settings(MEDIA_SERVE_PUBLIC=True, STORAGES=S3_STORAGES, MEDIA_S3_BUCKET=BUCKET)
class S3EndToEndTests(TestCase):
    """Lo que va a pasar en ECS: el logo se sube al bucket privado, la API
    devuelve /media/... y esa dirección lo trae del bucket."""

    def setUp(self):
        boto3.client("s3", region_name="us-east-2").create_bucket(
            Bucket=BUCKET, CreateBucketConfiguration={"LocationConstraint": "us-east-2"}
        )

    def test_a_saved_image_is_served_from_the_bucket(self):
        name = default_storage.save("accounts/avatars/foto.jpg", ContentFile(b"jpeg"))
        url = default_storage.url(name)
        self.assertTrue(url.startswith("/media/"))
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200)
        self.assertEqual(b"".join(response.streaming_content), b"jpeg")

    def test_the_monitor_reports_the_bucket(self):
        from apps.monitoring.checks import OK, check_disk

        status, detail = check_disk(None)
        self.assertEqual(status, OK)
        self.assertIn(BUCKET, detail)

    @override_settings(MEDIA_S3_BUCKET="otro-bucket-que-no-existe")
    def test_the_monitor_errors_when_the_bucket_cannot_be_reached(self):
        from apps.monitoring.checks import ERROR, check_disk

        with patch.object(default_storage, "exists", side_effect=RuntimeError("AccessDenied")):
            status, detail = check_disk(None)
        self.assertEqual(status, ERROR)
        self.assertIn("AccessDenied", detail)


class CheckMediaFilesCommandTests(TestCase):
    def setUp(self):
        media = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, media, ignore_errors=True)
        media_override = override_settings(MEDIA_ROOT=media)
        media_override.enable()
        self.addCleanup(media_override.disable)

    def test_reports_and_clears_lost_files(self):
        from apps.accounts.models import AccountSettings

        user = get_user_model().objects.create_user(username="logos@example.com", email="logos@example.com")
        account = AccountSettings.objects.create(user=user)
        account.logo.save("logo.png", ContentFile(b"png"))
        account.logo.storage.delete(account.logo.name)

        out = StringIO()
        call_command("check_media_files", stdout=out)
        self.assertIn("accounts.AccountSettings.logo: 1 faltante(s).", out.getvalue())
        account.refresh_from_db()
        self.assertTrue(account.logo)  # sin --clear no toca nada

        call_command("check_media_files", "--clear", stdout=StringIO())
        account.refresh_from_db()
        self.assertFalse(account.logo)
        out = StringIO()
        call_command("check_media_files", stdout=out)
        self.assertIn("Todos los archivos están.", out.getvalue())
