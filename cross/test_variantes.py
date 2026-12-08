import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import variantes as v


class TestNormalizar(unittest.TestCase):
    def test_nombre_antiguo(self):
        self.assertEqual(v.normalizar("Joseph Marin"), v.normalizar("Jose Marin"))

    def test_apellido_x_g(self):
        self.assertEqual(v.normalizar("Ana Ximeno"), v.normalizar("Ana Gimeno"))

    def test_acentos_y_particulas(self):
        self.assertEqual(v.normalizar("Luisa de la Roca"), v.normalizar("Luisa Roca"))

    def test_y_inicial(self):
        self.assertEqual(v.normalizar("Ysabel Roca"), v.normalizar("Isabel Roca"))

    def test_y_inicial_regla_general(self):
        # Ygnacio no esta en la tabla: lo resuelve la regla y > i
        self.assertEqual(v.normalizar("Ygnacio Roca"), v.normalizar("Ignacio Roca"))

    def test_apellidos_distintos_no_se_unen(self):
        # Lovar/Levar/Lobar no se declaran equivalentes
        self.assertNotEqual(v.normalizar("Luis Lovar"), v.normalizar("Luis Levar"))
        self.assertNotEqual(v.normalizar("Luis Levar"), v.normalizar("Luis Lobar"))


class TestClasificar(unittest.TestCase):
    LISTA = ["Anselmo Ximeno", "Rosa Prado"]

    def test_igual(self):
        self.assertEqual(v.clasificar("rosa prado", self.LISTA), ("igual", "Rosa Prado"))

    def test_variante_obliga_a_revisar(self):
        self.assertEqual(v.clasificar("Anselmo Gimeno", self.LISTA), ("variante", "Anselmo Ximeno"))

    def test_nuevo(self):
        self.assertEqual(v.clasificar("Carlos Vega", self.LISTA), ("nuevo", None))

    def test_es_variante_misma_cadena_no(self):
        self.assertFalse(v.es_variante("Rosa Prado", "rosa prado"))


class TestLimites(unittest.TestCase):
    def test_vacio(self):
        self.assertEqual(v.normalizar(""), "")
        self.assertEqual(v.clasificar("", []), ("nuevo", None))

    def test_solo_particulas(self):
        self.assertEqual(v.normalizar("de la"), "")

    def test_espacios_multiples(self):
        self.assertEqual(v.normalizar("  Ana    Roca "), "ana roca")

    def test_mayusculas_y_acentos_son_igual(self):
        self.assertEqual(v.clasificar("JOS\u00c9 ROCA", ["Jose Roca"])[0], "variante")

    def test_primer_token_es_nombre_no_apellido(self):
        # "Ximeno" como nombre de pila no se cambia a Jimeno
        self.assertEqual(v.normalizar("Ximeno Roca"), "ximeno roca")

    def test_lista_vacia(self):
        self.assertEqual(v.clasificar("Ana Roca", []), ("nuevo", None))

    def test_igual_gana_a_variante(self):
        lista = ["Jose Roca", "Joseph Roca"]
        self.assertEqual(v.clasificar("Joseph Roca", lista), ("igual", "Joseph Roca"))


class TestCache(unittest.TestCase):
    def test_lee_una_vez(self):
        llamadas = []

        def lector(cota, folio):
            llamadas.append((cota, folio))
            return {"texto": "acta inventada", "folio": folio}

        with tempfile.TemporaryDirectory() as d:
            c = v.CacheCota(os.path.join(d, "cache.json"))
            a = c.leer("3:1:AAAA-BBBB-CC", lector, folio=12)
            b = c.leer("3:1:AAAA-BBBB-CC", lector, folio=12)
            self.assertEqual(a, b)
            self.assertEqual(len(llamadas), 1)
            # persiste entre instancias
            c2 = v.CacheCota(os.path.join(d, "cache.json"))
            self.assertEqual(c2.obtener("3:1:AAAA-BBBB-CC", 12), a)
            # otro folio, otra lectura
            c2.leer("3:1:AAAA-BBBB-CC", lector, folio=13)
            self.assertEqual(len(llamadas), 2)

    def test_archivo_corrupto(self):
        with tempfile.TemporaryDirectory() as d:
            ruta = os.path.join(d, "c.json")
            with open(ruta, "w") as f:
                f.write("{no json")
            self.assertEqual(v.CacheCota(ruta).datos, {})


if __name__ == "__main__":
    unittest.main()
