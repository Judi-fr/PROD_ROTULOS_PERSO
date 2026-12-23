"""Deja con su nombre oficial las direcciones ya cargadas (ver
``apps.common.geo``): "mar del plata" y "Mar del plata" pasan a "Mar del Plata".
Lo que no se reconoce queda como estaba."""

from django.db import migrations

BATCH = 500


def normalize(apps, schema_editor):
    from apps.common import geo

    Address = apps.get_model("orders", "Address")
    changed = []
    # Sin updated_at: no la editó nadie.
    fields = ["city", "state", "department", "country", "postal_code"]
    for address in Address.objects.only("pk", *fields).iterator(chunk_size=BATCH):
        values = geo.normalize_place(
            city=address.city, state=address.state, postal_code=address.postal_code,
            country=address.country, department=address.department,
        )
        values["postal_code"] = address.postal_code
        if geo.is_argentina(address.country) and not geo.postal_code_error(address.postal_code):
            values["postal_code"] = geo.clean_postal_code(address.postal_code)
        if all(getattr(address, field) == value for field, value in values.items()):
            continue
        for field, value in values.items():
            setattr(address, field, value)
        changed.append(address)
        if len(changed) >= BATCH:
            Address.objects.bulk_update(changed, fields)
            changed = []
    if changed:
        Address.objects.bulk_update(changed, fields)


class Migration(migrations.Migration):
    dependencies = [("orders", "0008_address_official_names")]

    operations = [migrations.RunPython(normalize, migrations.RunPython.noop)]
