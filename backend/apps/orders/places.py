"""Contar pedidos por lugar: las Estadísticas del comercio y los Reportes del admin."""

from collections import Counter

from apps.carriers.common import province_code, province_name
from apps.common.text import fold


def place_counts(rows):
    """Cuántos pedidos hay por provincia y por ciudad, de pares ``(ciudad,
    provincia)``. Se juntan sin distinguir mayúsculas, espacios ni tildes ("CABA"
    y "caba "), y una provincia reconocida se junta con todas sus formas ("CABA",
    "Capital Federal", "Ciudad Autónoma de Buenos Aires") y sale con su nombre. Lo
    mismo una ciudad que se llama como su provincia (Córdoba en Córdoba).

    Devuelve ``(states, cities)``: ``{"name", "count"}`` y ``{"name", "state",
    "count"}``, de más a menos."""
    states = Counter()
    state_names = {}
    cities = Counter()
    city_names = {}
    for city, state in rows:
        city, state = (city or "").strip(), (state or "").strip()
        state_code = province_code(state)
        state_key = state_code or fold(state)
        if state:
            states[state_key] += 1
            state_names.setdefault(state_key, province_name(state_code) or state)
        if city:
            # "Capital" en Córdoba no es CABA: solo cuenta si coincide con la provincia.
            city_code = province_code(city)
            same_as_state = bool(city_code) and city_code == state_code
            key = (city_code if same_as_state else fold(city), state_key)
            cities[key] += 1
            city_names.setdefault(key, (province_name(city_code) if same_as_state else city, state))
    return (
        [{"name": state_names[key], "count": count} for key, count in states.most_common()],
        [
            {"name": city_names[key][0], "state": city_names[key][1], "count": count}
            for key, count in cities.most_common()
        ],
    )
