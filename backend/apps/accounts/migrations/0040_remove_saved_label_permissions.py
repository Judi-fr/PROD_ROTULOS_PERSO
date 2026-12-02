"""Quita los permisos de los rótulos guardados (labels.create y labels.delete):
esa función se eliminó el 2026-11-06 y no quedó nada que controlen, pero en
Roles y permisos (y dentro del acceso "Plantillas" de los perfiles) parecían
servir para algo. Lo ya asignado se borra con ellos (GroupRolePermission cuelga
en cascada), igual que en 0038."""
from django.db import migrations

REMOVED = ("labels.create", "labels.delete")


def remove_permissions(apps, schema_editor):
    apps.get_model("accounts", "GroupRolePermission").objects.filter(permission__key__in=REMOVED).delete()
    apps.get_model("accounts", "RolePermission").objects.filter(key__in=REMOVED).delete()


class Migration(migrations.Migration):
    dependencies = [("accounts", "0039_account_security")]

    operations = [migrations.RunPython(remove_permissions, migrations.RunPython.noop)]
