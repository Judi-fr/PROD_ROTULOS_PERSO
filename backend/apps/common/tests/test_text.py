"""``city_and_state``: la localidad sin repetir la ciudad cuando se llama
como su provincia."""

from django.test import SimpleTestCase

from apps.common.text import city_and_state


class CityAndStateTests(SimpleTestCase):
    def test_ciudad_y_provincia_distintas_van_las_dos(self):
        self.assertEqual(city_and_state("Rosario", "Santa Fe"), "Rosario, Santa Fe")

    def test_ciudad_igual_a_la_provincia_va_una_vez(self):
        caba = "Ciudad Autónoma de Buenos Aires"
        self.assertEqual(city_and_state(caba, caba), caba)

    def test_compara_sin_tildes_mayusculas_ni_espacios_de_mas(self):
        self.assertEqual(
            city_and_state("Ciudad Autónoma de Buenos Aires", " ciudad autonoma  de buenos aires"),
            "Ciudad Autónoma de Buenos Aires",
        )

    def test_falta_una_de_las_dos(self):
        self.assertEqual(city_and_state("Mendoza", ""), "Mendoza")
        self.assertEqual(city_and_state(None, "Salta"), "Salta")
        self.assertEqual(city_and_state("", None), "")
