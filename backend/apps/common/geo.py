"""Las direcciones de Argentina con sus nombres oficiales: provincia, localidad
(o barrio), comuna/partido/departamento y código postal.

"mar del plata", "MAR DEL PLATA" y "Mar del Plata" son el mismo lugar: sin esto
se contaban y se exportaban como tres. ``normalize_place`` deja el nombre oficial
**solo cuando lo reconoce sin dudas**; lo que no reconoce queda como vino, porque
un paquete no puede terminar en otro lado por una corrección nuestra.

Los datos (``data/argentina.json``) los arma ``manage.py update_geo_data``. Los
códigos postales salen de fuentes públicas, no de Correo Argentino: puede faltar
alguno poco usado. Por eso un código desconocido se avisa y no se rechaza; lo que se
rechaza es lo imposible (ver ``postal_code_error``).
"""

import json
import re
from collections import defaultdict
from functools import lru_cache
from pathlib import Path

from apps.common.text import fold

DATA_FILE = Path(__file__).resolve().parent / "data" / "argentina.json"

COUNTRY = "Argentina"
CABA = "C"
# Cómo queda la ciudad cuando es la Capital entera y no un barrio.
CABA_CITY = "CABA"

MIN_POSTAL_CODE, MAX_POSTAL_CODE = 1000, 9431

# Con la letra de la provincia: B7600ABC, o B7600 como lo escribe mucha gente.
_CPA = re.compile(r"^([A-HJ-NP-Z])(\d{4})([A-Z]{3})?$")
_FOUR_DIGITS = re.compile(r"^\d{4}$")

# Abreviaturas de los nombres de lugares, como palabra entera.
_ABBREVIATIONS = {
    "gral": "general", "gob": "gobernador", "cnel": "coronel", "tte": "teniente", "cte": "comandante",
    "sta": "santa", "sto": "santo", "pto": "puerto", "pte": "presidente", "ing": "ingeniero",
    "alte": "almirante", "cap": "capitan", "gdor": "gobernador", "pcia": "provincia",
}
_LOCALITY_ALIASES = {
    (CABA, "boca"): "la boca",
    (CABA, "paternal"): "la paternal",
    (CABA, "montserrat"): "monserrat",
    ("B", "mdq"): "mar del plata",
}


def place_key(name):
    """Con qué se comparan dos nombres de lugar: sin mayúsculas, tildes, puntos,
    espacios de más ni abreviaturas."""
    words = re.sub(r"[^a-z0-9]+", " ", fold(name)).split()
    return " ".join(_ABBREVIATIONS.get(word, word) for word in words)


def _carriers_common():
    # Acá adentro: carriers importa pedidos, que importan este módulo.
    from apps.carriers import common

    return common


def province_code(state, postal_code=""):
    return _carriers_common().province_code(state, postal_code)


def province_name(code):
    return _carriers_common().province_name(code)


@lru_cache(maxsize=1)
def _data():
    raw = json.loads(DATA_FILE.read_text(encoding="utf-8"))
    provinces = {}
    everywhere = defaultdict(set)
    for code, row in raw["provinces"].items():
        localities = defaultdict(list)
        for name, department, postal_codes in row["localities"]:
            localities[place_key(name)].append((name, department, postal_codes))
        for key in localities:
            everywhere[key].add(code)
        provinces[code] = {
            "rows": row["localities"],
            "localities": dict(localities),
            "departments": {place_key(name): name for name in row["departments"]},
        }
    return {"provinces": provinces, "everywhere": dict(everywhere), "postal_codes": raw["postal_codes"]}


def is_argentina(country):
    return fold(country).strip() in ("", "argentina", "ar", "arg", "republica argentina")


def provinces():
    """``[{"code", "name"}]`` en orden alfabético."""
    names = _carriers_common().PROVINCES
    return sorted(({"code": code, "name": name} for code, name in names.items()), key=lambda row: fold(row["name"]))


def localities(code):
    """``[{"name", "department", "postal_codes"}]`` de una provincia."""
    province = _data()["provinces"].get(code)
    rows = province["rows"] if province else []
    return [{"name": name, "department": department, "postal_codes": codes} for name, department, codes in rows]


def _find_localities(code, city):
    key = place_key(city)
    key = _LOCALITY_ALIASES.get((code, key), key)
    return _data()["provinces"][code]["localities"].get(key, []) if code in _data()["provinces"] else []


def _is_whole_caba(city, code):
    """La Capital entera escrita como ciudad. "Capital" sola también es la
    cabecera de otras provincias: cuenta solo si la provincia ya es CABA."""
    if code not in ("", CABA) or province_code(city) != CABA:
        return False
    return code == CABA or fold(city).strip() not in ("capital", "c")


def digits(postal_code):
    return _carriers_common().postal_code_digits(postal_code)


def clean_postal_code(value):
    return re.sub(r"[\s.\-]", "", str(value or "")).upper()


def _provinces_of(postal_code):
    return _data()["postal_codes"].get(digits(postal_code), "")


def postal_code_exists(postal_code):
    return digits(postal_code) in _data()["postal_codes"]


def normalize_place(*, city, state, postal_code="", country="", department="", guess_province=False):
    """``{city, state, department, country}`` con los nombres oficiales.

    Una provincia que no vino no se completa: un pedido sin provincia se frena al
    despachar para que alguien la confirme. ``guess_province`` la propone, para un
    formulario donde la persona la ve antes de guardar."""
    result = {
        "city": " ".join(str(city or "").split()),
        "state": " ".join(str(state or "").split()),
        "department": " ".join(str(department or "").split()),
        "country": country,
    }
    if not is_argentina(country):
        return result
    result["country"] = COUNTRY
    code = province_code(result["state"])
    if not result["state"] and guess_province:
        code = _guess_province(result["city"], postal_code)
    if code:
        result["state"] = province_name(code)
    elif result["state"]:
        return result  # una provincia que no se reconoce: no se adivina el resto

    if _is_whole_caba(result["city"], code):
        result["city"] = CABA_CITY
        return result
    if not code:
        # Sin provincia, el nombre se corrige igual si se escribe de una sola
        # manera en todo el país ("mar del plata").
        names = {
            row[0] for other in _data()["everywhere"].get(place_key(result["city"]), ())
            for row in _find_localities(other, result["city"])
        }
        if len(names) == 1:
            result["city"] = names.pop()
        return result

    found = _find_localities(code, result["city"])
    known_departments = _data()["provinces"][code]["departments"]
    if found:
        if len({row[0] for row in found}) == 1:
            result["city"] = found[0][0]
        options = {row[1] for row in found}
        chosen = known_departments.get(place_key(result["department"]), "")
        if chosen in options:
            result["department"] = chosen
        else:
            # Con el mismo nombre en dos partidos no se elige uno por el comerciante.
            result["department"] = options.pop() if len(options) == 1 else ""
    elif place_key(result["city"]) in known_departments:
        # Escribió el partido en vez de la localidad ("General Pueyrredón").
        result["city"] = result["department"] = known_departments[place_key(result["city"])]
    return result


def _guess_province(city, postal_code):
    """La provincia que no vino, solo si el código postal y la localidad
    coinciden en una sola."""
    if _is_whole_caba(city, ""):
        return CABA if not postal_code or CABA in _provinces_of(postal_code) else ""
    options = set(_provinces_of(postal_code)) & _data()["everywhere"].get(place_key(city), set())
    return options.pop() if len(options) == 1 else ""


def postal_code_error(postal_code, state=""):
    """Lo que hace imposible a un código postal argentino, o ``""``."""
    value = clean_postal_code(postal_code)
    if not value:
        return ""
    cpa = _CPA.match(value)
    if not cpa and not _FOUR_DIGITS.match(value):
        return "El código postal son 4 números (7600), solos o con la letra de la provincia (B7600 o B7600ABC)."
    if not MIN_POSTAL_CODE <= int(digits(value)) <= MAX_POSTAL_CODE:
        return f"El código postal {digits(value)} no existe: van del {MIN_POSTAL_CODE} al {MAX_POSTAL_CODE}."
    code = province_code(state)
    if cpa and code and cpa.group(1) != code:
        return (
            f"El código postal {value} es de {province_name(cpa.group(1))}, "
            f"pero la provincia es {province_name(code)}."
        )
    return ""


def postal_code_warning(postal_code, state="", city=""):
    """Lo que hace dudar de un código postal que podría estar bien, o ``""``."""
    value = clean_postal_code(postal_code)
    if not value or postal_code_error(value, state):
        return ""
    number = digits(value)
    if not postal_code_exists(value):
        return f"No encontramos el código postal {number} entre los que existen en Argentina."
    code, options = province_code(state), _provinces_of(value)
    if code and options and code not in options:
        names = " o ".join(province_name(option) for option in options)
        return f"El código postal {number} es de {names}, no de {province_name(code)}."
    if code and city:
        known = {item for row in _find_localities(code, city) for item in row[2]}
        if known and number not in known:
            shown = ", ".join(sorted(known)[:3])
            return f"El código postal {number} no es el que figura para {city} ({shown})."
    return ""


def address_issue(address):
    """Qué revisar del código postal de una dirección ya guardada, o ``""``. La
    localidad con otro código no se marca: las ciudades grandes tienen varios y
    no están todos."""
    if not is_argentina(address.country):
        return ""
    if not address.postal_code:
        return "Falta el código postal."
    return postal_code_error(address.postal_code, address.state) or postal_code_warning(
        address.postal_code, address.state
    )


def check_address(data):
    """Lo que ve quien carga una dirección: la versión corregida, los errores (no
    se puede guardar) y los avisos (se puede, si está seguro)."""
    place = normalize_place(
        city=data.get("city"), state=data.get("state"), postal_code=data.get("postal_code"),
        country=data.get("country"), department=data.get("department"), guess_province=True,
    )
    errors, warnings = {}, []
    if is_argentina(data.get("country")):
        postal_code = clean_postal_code(data.get("postal_code"))
        error = postal_code_error(postal_code, place["state"])
        if error:
            errors["postal_code"] = error
        warning = postal_code_warning(postal_code, place["state"], place["city"])
        if warning:
            warnings.append(warning)
        code = province_code(place["state"])
        if place["state"] and not code:
            errors["state"] = "Elegí la provincia de la lista."
        known = place["city"] == CABA_CITY or _find_localities(code, place["city"]) or place["department"]
        if code and place["city"] and not known:
            warnings.append(f"No encontramos «{place['city']}» entre las localidades de {place['state']}.")
    return {"address": place, "errors": errors, "warnings": warnings}
