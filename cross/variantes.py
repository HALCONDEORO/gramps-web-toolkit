"""Variantes ortograficas para la comprobacion "nuevo" y cache por cota.

Solo sirve para encontrar CANDIDATOS al cruzar un nombre contra la lista
"ya consta". Nunca une personas ni apellidos: el resultado es una pista
("posible variante"), no una identidad. Lovar/Levar/Lobar se mantienen
como grafias distintas salvo que el usuario las declare equivalentes.
"""
import json
import re
import unicodedata

# Equivalencias historicas de grafia dentro de un mismo nombre propio.
# Cada clave se reduce al valor tras la normalizacion.
_NOMBRES = {
    "joseph": "jose", "josef": "jose", "jph": "jose",
    "pasqual": "pascual", "pasquala": "pascuala",
    "maria": "maria", "mariana": "mariana",
    "ysabel": "isabel", "ysavel": "isabel",
    "ynes": "ines",
    "thomas": "tomas", "theresa": "teresa", "tereza": "teresa",
    "xpoval": "cristobal", "christobal": "cristobal",
    "ginesa": "ginesa", "geronimo": "jeronimo",
}

_APELLIDOS = {
    "ximeno": "jimeno", "gimeno": "jimeno", "ximenez": "jimenez",
    "gimenez": "jimenez", "xemeno": "jimeno",
    "ernandez": "hernandez", "fernandes": "fernandez",
    "garzia": "garcia", "lopes": "lopez", "peres": "perez",
    "martines": "martinez", "gomes": "gomez", "ibanes": "ibanez",
}


def quitar_acentos(texto):
    d = unicodedata.normalize("NFD", texto)
    return "".join(c for c in d if unicodedata.category(c) != "Mn")


def _limpiar(token):
    return quitar_acentos(token).lower().strip(".,;:()[]\"'")


def _forma_base(token, tabla):
    t = _limpiar(token)
    if t in tabla:
        return tabla[t]
    # grafias antiguas sistematicas: ph>f, y inicial>i, z final>s se mantienen aparte
    t = t.replace("ph", "f")
    if t.startswith("y") and len(t) > 2:
        t = "i" + t[1:]
    t = t.replace("bb", "b").replace("ff", "f")
    return t


def normalizar(nombre, apellido_ultimo=False):
    """Devuelve la forma base de un nombre completo.

    Los tokens que son particulas ("de", "del", "la") se descartan.
    El ultimo token se trata como apellido si apellido_ultimo es True.
    """
    particulas = {"de", "del", "la", "las", "los", "y", "e"}
    tokens = [t for t in re.split(r"\s+", nombre.strip()) if t]
    tokens = [t for t in tokens if _limpiar(t) not in particulas]
    salida = []
    for i, t in enumerate(tokens):
        es_apellido = i > 0 or apellido_ultimo
        tabla = _APELLIDOS if es_apellido else _NOMBRES
        salida.append(_forma_base(t, tabla))
    return " ".join(salida)


def es_variante(a, b):
    """True si a y b solo difieren en grafia (pista, no identidad)."""
    return normalizar(a) == normalizar(b) and a.strip().lower() != b.strip().lower()


def clasificar(nombre, ya_consta):
    """Cruza un nombre contra la lista 'ya consta'.

    Devuelve ('igual'|'variante'|'nuevo', coincidencia|None).
    'variante' obliga a revisar a mano: nunca se funde sola.
    """
    base = normalizar(nombre)
    for existente in ya_consta:
        if nombre.strip().lower() == existente.strip().lower():
            return "igual", existente
    for existente in ya_consta:
        if normalizar(existente) == base:
            return "variante", existente
    return "nuevo", None


class CacheCota:
    """Cache en disco de lecturas por cota (ark, folio). Evita releer imagenes."""

    def __init__(self, ruta):
        self.ruta = ruta
        try:
            with open(ruta, encoding="utf-8") as f:
                self.datos = json.load(f)
        except (FileNotFoundError, json.JSONDecodeError):
            self.datos = {}

    @staticmethod
    def clave(cota, folio=None):
        return cota.strip() + ("#" + str(folio).strip() if folio is not None else "")

    def obtener(self, cota, folio=None):
        return self.datos.get(self.clave(cota, folio))

    def guardar(self, cota, lectura, folio=None):
        self.datos[self.clave(cota, folio)] = lectura
        with open(self.ruta, "w", encoding="utf-8") as f:
            json.dump(self.datos, f, ensure_ascii=False, indent=2, sort_keys=True)

    def leer(self, cota, lector, folio=None):
        """Devuelve la lectura cacheada o llama a lector(cota, folio) y la guarda."""
        previa = self.obtener(cota, folio)
        if previa is not None:
            return previa
        nueva = lector(cota, folio)
        self.guardar(cota, nueva, folio)
        return nueva
