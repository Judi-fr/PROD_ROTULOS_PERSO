"""Rearma ``apps/common/data/argentina.json``: provincias, localidades (con su
comuna, partido o departamento) y códigos postales de Argentina.

    python manage.py update_geo_data

Se corre a mano cuando haga falta actualizar los datos (la app nunca lo llama:
usa el archivo guardado). Fuentes, todas públicas y sin clave:

- Georef (datos.gob.ar, CC BY 4.0): provincias, departamentos y localidades.
- GeoNames (geonames.org, CC BY 4.0): códigos postales con su localidad. No trae
  CABA.
- Sucursales de Andreani: qué códigos postales atiende. Completa los que a
  GeoNames le faltan, sin decir de qué localidad son. Para CABA no sirve: dice
  atender los 500 números del rango, existan o no.
- Registro Nacional de Sociedades (datos.jus.gob.ar, CC BY 4.0): los códigos de
  CABA que se usan de verdad, según el domicilio de 1,4 millones de sociedades.
  Son 230 MB comprimidos: el comando tarda alrededor de un minuto.
"""

import csv
import io
import json
import re
import tempfile
import zipfile
from collections import Counter, defaultdict

import requests
from django.core.management.base import BaseCommand

from apps.common.geo import CABA, DATA_FILE, MAX_POSTAL_CODE, place_key
from apps.carriers.common import PROVINCES, province_code

GEOREF = "https://apis.datos.gob.ar/georef/api"
GEONAMES = "https://download.geonames.org/export/zip/AR.zip"
ANDREANI = "https://apis.andreani.com/v2/sucursales"

COMPANIES = (
    "https://datos.jus.gob.ar/dataset/ee83de85-4305-4c53-9a9f-fd3d15e42c36/resource/"
    "1c5fa113-2da8-4b0f-b842-68d9026bba66/download/registro-nacional-sociedades-2026-tercer-bimestre.zip"
)

# Un código de CABA existe si lo usan muchas sociedades o, si son pocas (los
# 1300-1399 son de un edificio o una cuadra del centro), si varias comparten la
# calle. Un error de tipeo aparece suelto y cada vez en una calle distinta.
MANY_COMPANIES = 30
FEW_COMPANIES = 4
MIN_STREET_SHARE = 0.3

# Rangos de códigos de 4 dígitos que existen; fuera de ellos, lo que diga
# Andreani (9999, 1599) son comodines internos suyos.
CABA_RANGE = range(1000, 1500)
REST_RANGE = range(1601, MAX_POSTAL_CODE + 1)

# GeoNames tiene lugares puestos en una provincia equivocada: una provincia
# cuenta para un código (o para sus dos primeros dígitos) si tiene al menos esta
# parte de sus lugares.
MIN_PROVINCE_SHARE = 0.1

# Barrios de CABA como los conoce la gente, no como figuran en Georef.
RENAMED = {
    (CABA, "Boca"): "La Boca",
    (CABA, "Paternal"): "La Paternal",
    (CABA, "Nuñez"): "Núñez",
}


def main_provinces(counter):
    total = sum(counter.values())
    return sorted(code for code, count in counter.items() if count / total >= MIN_PROVINCE_SHARE)


def used_caba_codes(rows):
    """Los códigos de CABA que existen según ``rows``: filas del Registro
    Nacional de Sociedades (una por actividad de cada sociedad, seguidas)."""
    streets = defaultdict(Counter)
    previous = None
    for row in rows:
        if row["cuit"] == previous:
            continue
        previous = row["cuit"]
        found = set()
        for kind in ("fiscal", "legal"):
            code = (row[f"dom_{kind}_cp"] or "").strip()
            if re.fullmatch(r"\d{4}", code) and int(code) in CABA_RANGE:
                found.add((code, place_key(row[f"dom_{kind}_calle"] or "")))
        for code, street in found:
            streets[code][street] += 1
    codes = set()
    for code, counter in streets.items():
        total, top = sum(counter.values()), counter.most_common(1)[0][1]
        if total >= MANY_COMPANIES or (total >= FEW_COMPANIES and top / total >= MIN_STREET_SHARE):
            codes.add(code)
    return codes


def build(georef_departments, georef_localities, geonames_rows, andreani_codes, caba_codes):
    departments = {row["id"]: row["nombre"] for row in georef_departments}
    by_province = defaultdict(set)
    codes = {}
    for row in georef_departments:
        code = province_code(row["provincia"]["nombre"])
        codes[row["provincia"]["id"]] = code
        by_province[code].add(row["nombre"])

    localities = defaultdict(set)
    census = defaultdict(set)
    for row in georef_localities:
        code = codes[row["provincia"]["id"]]
        department = departments.get(row["departamento"]["id"], row["departamento"]["nombre"])
        name = RENAMED.get((code, row["nombre"]), row["nombre"])
        if code == CABA and place_key(name) == "ciudad de buenos aires":
            continue  # la ciudad entera no es un barrio
        localities[code].add((name, department))
        if code != CABA and row["localidad_censal"]["nombre"]:
            census[code].add((row["localidad_censal"]["nombre"], department))
    # La ciudad que Georef solo nombra como cabecera de sus barrios.
    for code, rows in census.items():
        known = {place_key(name) for name, _ in localities[code]}
        localities[code] |= {row for row in rows if place_key(row[0]) not in known}

    provinces_of = defaultdict(Counter)
    prefixes = defaultdict(Counter)
    codes_of_place = defaultdict(set)
    for row in geonames_rows:
        postal_code, place, code = row[1], row[2], province_code(row[3])
        provinces_of[postal_code][code] += 1
        prefixes[postal_code[:2]][code] += 1
        codes_of_place[(code, place_key(place.split("(")[0]))].add(postal_code)

    postal_codes = {code: CABA for code in caba_codes}
    for postal_code, counter in provinces_of.items():
        postal_codes[postal_code] = "".join(main_provinces(counter))
    for postal_code in andreani_codes:
        if postal_code.isdigit() and int(postal_code) in REST_RANGE and postal_code not in postal_codes:
            nearby = prefixes.get(postal_code[:2])
            postal_codes[postal_code] = "".join(main_provinces(nearby)) if nearby else ""

    return {
        "provinces": {
            code: {
                "departments": sorted(by_province[code], key=place_key),
                "localities": [
                    [name, department, sorted(codes_of_place.get((code, place_key(name)), ()))]
                    for name, department in sorted(localities[code], key=lambda row: (place_key(row[0]), row[1]))
                ],
            }
            for code in PROVINCES
        },
        "postal_codes": dict(sorted(postal_codes.items())),
    }


class Command(BaseCommand):
    help = "Vuelve a bajar provincias, localidades y códigos postales de Argentina."

    def handle(self, *args, **options):
        def get(url, **params):
            response = requests.get(url, params=params, timeout=60)
            response.raise_for_status()
            return response

        departments = get(f"{GEOREF}/departamentos", max=1000, campos="id,nombre,provincia.id,provincia.nombre")
        localities = get(
            f"{GEOREF}/localidades",
            max=5000,
            campos="id,nombre,provincia.id,departamento.id,departamento.nombre,localidad_censal.nombre",
        )
        with zipfile.ZipFile(io.BytesIO(get(GEONAMES).content)) as archive:
            rows = [line.split("\t") for line in archive.read("AR.txt").decode("utf-8").splitlines() if line]
        branches = get(ANDREANI).json()
        andreani = {str(code) for branch in branches for code in branch.get("codigosPostalesAtendidos") or []}

        with tempfile.TemporaryFile() as download:
            with requests.get(COMPANIES, stream=True, timeout=60) as response:
                response.raise_for_status()
                for chunk in response.iter_content(1024 * 1024):
                    download.write(chunk)
            with zipfile.ZipFile(download) as archive, archive.open(max(archive.namelist())) as companies:
                caba = used_caba_codes(
                    csv.DictReader(io.TextIOWrapper(companies, encoding="utf-8-sig", errors="replace", newline=""))
                )

        data = build(departments.json()["departamentos"], localities.json()["localidades"], rows, andreani, caba)
        DATA_FILE.parent.mkdir(exist_ok=True)
        DATA_FILE.write_text(
            json.dumps(data, ensure_ascii=False, separators=(",", ":")).replace("]],", "]],\n") + "\n",
            encoding="utf-8",
        )
        self.stdout.write(
            f"{sum(len(row['localities']) for row in data['provinces'].values())} localidades y "
            f"{len(data['postal_codes'])} códigos postales en {DATA_FILE}."
        )
