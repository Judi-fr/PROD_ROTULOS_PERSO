"""Nombres oficiales de provincias y localidades y control del código postal."""

from django.test import SimpleTestCase

from apps.common import geo
from apps.common.text import city_and_state
from apps.orders.management.commands.update_geo_data import used_caba_codes


def place(city, state="", postal_code="", **extra):
    row = geo.normalize_place(city=city, state=state, postal_code=postal_code, **extra)
    return row["city"], row["department"], row["state"]


class NormalizePlaceTests(SimpleTestCase):
    def test_every_way_of_writing_a_city_is_the_same_city(self):
        expected = ("Mar del Plata", "General Pueyrredón", "Buenos Aires")
        for city in ("mar del plata", "Mar del plata", "MAR DEL PLATA", " mar  del plata ", "mdq"):
            for state in ("Buenos Aires", "bs as", "BUENOS AIRES", "Provincia de Buenos Aires"):
                self.assertEqual(place(city, state), expected)

    def test_a_neighbourhood_brings_its_comuna(self):
        self.assertEqual(place("palermo", "caba"), ("Palermo", "Comuna 14", "Ciudad Autónoma de Buenos Aires"))
        self.assertEqual(place("boca", "Capital Federal")[0], "La Boca")

    def test_the_whole_capital_is_one_city(self):
        for city in ("CABA", "Capital Federal", "ciudad autonoma de buenos aires"):
            self.assertEqual(place(city, "caba"), ("CABA", "", "Ciudad Autónoma de Buenos Aires"))
            self.assertEqual(place(city, ""), ("CABA", "", ""))
        self.assertEqual(city_and_state("CABA", "Ciudad Autónoma de Buenos Aires"), "Ciudad Autónoma de Buenos Aires")

    def test_capital_of_another_province_is_not_caba(self):
        self.assertEqual(place("Capital", "Córdoba")[2], "Córdoba")
        self.assertEqual(place("Capital", ""), ("Capital", "", ""))

    def test_what_is_not_recognized_stays_as_written(self):
        self.assertEqual(place("Barrio Los Teros", "Buenos Aires"), ("Barrio Los Teros", "", "Buenos Aires"))
        self.assertEqual(place("mar del plata", "Narnia"), ("mar del plata", "", "Narnia"))

    def test_a_missing_province_is_only_proposed_to_whoever_fills_the_form(self):
        self.assertEqual(place("rosario", "", "2000"), ("Rosario", "", ""))
        self.assertEqual(place("rosario", "", "2000", guess_province=True)[2], "Santa Fe")
        # Y solo si la localidad y el código postal coinciden en una.
        self.assertEqual(place("san isidro", "", guess_province=True)[2], "")
        self.assertEqual(place("rosario", "", "7600", guess_province=True)[2], "")

    def test_same_name_in_two_departments_is_not_chosen_for_the_merchant(self):
        repeated = [row for row in geo.localities("M") if row["name"] == "San José"]
        self.assertGreater(len({row["department"] for row in repeated}), 1)
        self.assertEqual(place("san jose", "Mendoza"), ("San José", "", "Mendoza"))
        chosen = repeated[0]["department"]
        self.assertEqual(place("san jose", "Mendoza", department=chosen), ("San José", chosen, "Mendoza"))

    def test_other_countries_are_left_alone(self):
        row = geo.normalize_place(city="cordoba", state="cordoba", country="España")
        self.assertEqual((row["city"], row["state"], row["country"]), ("cordoba", "cordoba", "España"))


class PostalCodeTests(SimpleTestCase):
    def test_impossible_codes(self):
        for code in ("3", "76000", "0000", "9999", "abcd", "7600ABC"):
            self.assertTrue(geo.postal_code_error(code), code)
        for code in ("C1425ABC", "C1425"):
            self.assertIn("Córdoba", geo.postal_code_error(code, "Córdoba"))

    def test_real_codes_pass(self):
        for code, state, city in (
            ("7600", "Buenos Aires", "Mar del Plata"), ("B7600ABC", "Buenos Aires", "Mar del Plata"),
            ("c1425abc", "CABA", "Palermo"), ("S2000", "Santa Fe", "Rosario"), ("5000", "Córdoba", "Córdoba"), ("9410", "Tierra del Fuego", "Ushuaia"),
            ("2000", "Santa Fe", "Rosario"), ("4400", "Salta", "Salta"), ("", "", ""),
        ):
            self.assertEqual((geo.postal_code_error(code, state), geo.postal_code_warning(code, state, city)), ("", ""), code)

    def test_doubtful_codes_are_a_warning(self):
        self.assertIn("No encontramos", geo.postal_code_warning("3999"))
        self.assertIn("Ciudad Autónoma", geo.postal_code_warning("1425", "Mendoza"))
        self.assertIn("1900", geo.postal_code_warning("7600", "Buenos Aires", "La Plata"))

    def test_caba_codes_are_known_one_by_one(self):
        # 1107 Puerto Madero, 1349 una cuadra de Florida, 1425 Palermo.
        for code in ("1001", "1107", "1349", "1425", "C1440ABC"):
            self.assertEqual(geo.postal_code_warning(code, "CABA"), "", code)
        for code in ("1000", "1299", "1411", "1450", "1499"):
            self.assertIn("No encontramos", geo.postal_code_warning(code, "CABA"), code)

    def test_a_typo_in_the_registry_is_not_a_code(self):
        def company(cuit, code, street, legal_code="", legal_street=""):
            return {
                "cuit": cuit, "dom_fiscal_cp": code, "dom_fiscal_calle": street,
                "dom_legal_cp": legal_code, "dom_legal_calle": legal_street,
            }

        rows = [company(f"a{n}", "1425", f"Calle {n}") for n in range(30)]  # muchas, de todo un barrio
        rows += [company(f"b{n}", " 1349", "FLORIDA") for n in range(4)]  # pocas, de una cuadra
        rows += [company(f"c{n}", "1411", f"Otra {n}") for n in range(4)]  # sueltas: errores
        rows += [company("d", "1450", "Lima", "1450", "Lima")] * 5  # la misma sociedad, una fila por actividad
        rows += [company(f"e{n}", "5000", "Colón") for n in range(40)]  # no es CABA
        self.assertEqual(used_caba_codes(rows), {"1425", "1349"})

    def test_every_province_has_its_localities(self):
        for row in geo.provinces():
            self.assertTrue(geo.localities(row["code"]), row["name"])
