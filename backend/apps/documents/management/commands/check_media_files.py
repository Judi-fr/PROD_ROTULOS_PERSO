"""``python manage.py check_media_files [--clear]`` — qué archivos nombra la
base que el almacenamiento ya no tiene.

En ECS los archivos vivían en el disco de cada tarea y se perdían al
reemplazarla (hasta 2026-12-09, cuando pasaron a S3): quedaron filas con el
nombre de un logo, una foto o un PDF que no existe. Sin ``--clear`` solo los
cuenta por campo. Con ``--clear`` vacía los campos que admiten quedar vacíos
(logos, fotos de perfil, miniaturas, PDF de lotes...), así las pantallas
muestran "sin logo" y el comerciante sabe que tiene que subirlo de nuevo, en
vez de una imagen rota. Los que no admiten vacío (imágenes de plantillas,
fotos de rótulos, planillas importadas) solo se informan. Las miniaturas de
plantillas se regeneran con ``generate_template_thumbnails``.
"""

from django.apps import apps
from django.core.management.base import BaseCommand
from django.db import models


def file_fields():
    """(modelo, campo) de cada FileField/ImageField de las apps del proyecto."""
    for model in apps.get_models():
        if not model.__module__.startswith("apps."):
            continue
        for field in model._meta.get_fields():
            if isinstance(field, models.FileField):
                yield model, field


def missing_files(model, field):
    """Pk de las filas cuyo archivo no está en el almacenamiento."""
    missing = []
    rows = model._base_manager.exclude(**{field.name: ""}).exclude(**{f"{field.name}__isnull": True})
    for pk, name in rows.values_list("pk", field.name).iterator():
        if not field.storage.exists(name):
            missing.append(pk)
    return missing


class Command(BaseCommand):
    help = "Cuenta (y con --clear vacía) los campos de archivo cuyo archivo ya no existe."

    def add_arguments(self, parser):
        parser.add_argument("--clear", action="store_true", help="Vaciar los campos que admiten quedar vacíos.")

    def handle(self, *args, clear=False, **options):
        total = 0
        for model, field in file_fields():
            missing = missing_files(model, field)
            if not missing:
                continue
            total += len(missing)
            label = f"{model._meta.label}.{field.name}"
            if clear and field.null:
                model._base_manager.filter(pk__in=missing).update(**{field.name: None})
                self.stdout.write(f"{label}: {len(missing)} faltante(s), vaciado(s).")
            elif clear:
                self.stdout.write(f"{label}: {len(missing)} faltante(s), no admite vacío: quedan como están.")
            else:
                self.stdout.write(f"{label}: {len(missing)} faltante(s).")
        if total:
            self.stdout.write(self.style.WARNING(f"Archivos faltantes: {total}."))
        else:
            self.stdout.write(self.style.SUCCESS("Todos los archivos están."))
