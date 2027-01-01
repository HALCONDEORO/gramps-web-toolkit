---
title: "Las fichas del Atlas desde un mapa cerrado: gwt-atlas-fichas"
description: "Escribe las fichas de una colección cerrada en el esquema del Atlas, con la auditoría por campo ya rellena y los rechazos que impiden publicar una ficha deshonesta."
---

# gwt-atlas-fichas: las fichas del Atlas desde un mapa cerrado

Cuando una colección se cierra, el trabajo que queda es siempre el mismo: una ficha por serie en el esquema de
`fuentes.json` y una auditoría que diga qué campo está verificado, con qué fuente, y cuál solo declarado. El mapa
cerrado ya tiene todo eso. Este comando lo convierte en las fichas y en la auditoría, sin red y sin dependencias.

```
gwt-atlas-fichas --mapa MAPA.json --out FICHAS.json [--auditoria AUDITORIA.md]
```

**Genera, no publica.** La revisión y la comprobación sin sesión antes de publicar siguen siendo un paso aparte, y
la PR al Atlas pasa por su propia auditoría.

## Qué escribe

- Una ficha por **serie**, nunca una por película. El inventario de películas se queda en el mapa: no viaja a las
  fichas ni a la auditoría.
- Si el mapa trae `fondo`, una ficha más de nivel `Fondo de reproducción`.
- La auditoría por campo en Markdown, con el estado de cada uno.

## Qué declara, y cómo

| En el mapa | En la ficha |
|---|---|
| `huecos` | «Sin película en esta colección: AAAA-AAAA. El hueco es de la copia digital, no del archivo» |
| `imagenes` sin `medido` | «declarado por la plataforma, no medido imagen a imagen» |
| `imagenes` con `medido: true` en todas las películas | «medido imagen a imagen» |
| `archivo.estado: deducido` | La nota dice que el archivo titular está deducido y pendiente de confirmar, y la ficha lleva `archivo_deducido: true` |
| `archivo.estado: confirmado` | Sin aviso: se dio por confirmado con el archivo |
| `acceso_comprobado` | «Comprobado sin sesión el AAAA-MM-DD: …» con la nota del mapa |
| `signatura` vacía | «Sin cota de archivo conocida» |
| `identidad` de la serie | Primera frase de la nota: con qué se probó el punto |

## El mapa

```json
{
  "municipio": "…", "ine": "30016", "punto": "…", "provincia": "…", "codigo_territorio": "30",
  "url": "https://…",
  "acceso": "Imágenes abiertas | Visor o descarga enlazados | Solo ficha | Acceso no comprobado",
  "acceso_comprobado": {"sin_sesion": "2027-01-01", "nota": "qué se ve sin cuenta"},
  "fecha_cotejo": "2027-01-01",
  "archivo": {"nombre": "…", "estado": "confirmado | deducido"},
  "coleccion": {"plataforma": "FamilySearch", "id": "…", "ficha": "…"},
  "series": [
    {"serie": "Bautismos", "desde": "1806", "hasta": "1881",
     "identidad": "con qué se probó el punto",
     "peliculas": [{"film": "…", "desde": "1806", "hasta": "1816", "imagenes": 2339}],
     "huecos": [{"desde": "1867", "hasta": "1868"}]}
  ],
  "fondo": {"desde": "1801", "hasta": "1881", "signatura": "", "nota": "…"}
}
```

## Lo que exige el mapa, campo por campo

| Campo de la serie | Qué tiene que traer |
|---|---|
| `serie` (o `tipo_acto`) | El tipo de acto; dos series no pueden llamarse igual |
| `desde` / `hasta` | Años de la serie |
| `procedencia` | `inventario de película`, `catálogo del archivo` o `acta leída`; viaja a la ficha |
| `peliculas` | Cada una con `film` o `dgs`, sus años y, si hay recuento, `declarado: true` |
| `soporte` | `sin soporte digital` cuando no hay película: entonces la ficha lo dice |
| `huecos` | Cada uno con `desde`, `hasta` y `causa`: `hueco de la copia`, `hueco del archivo` o `sin comprobar` |
| `signatura` | O `sin_cota: true` si no hay cota conocida |
| `siguiente_paso` | El de la serie, o el del mapa |

Y en el mapa: `municipio`, `ine` (cinco dígitos), `punto`, `provincia`, `codigo_territorio` (dos dígitos),
`fecha_cotejo`, `acceso`, `archivo: {nombre, estado}` y `url` o `url_motivo`.

## Lo que rechaza (exit 2), y no escribe nada

- Falta municipio, punto, provincia, código de territorio, url o acceso.
- El código de municipio no tiene cinco dígitos, o el de territorio no tiene dos.
- La url no es `https`.
- El `acceso` no es uno de los cuatro valores de arriba.
- Una serie sin nombre, sin años, con `hasta` antes de `desde`, o repetida (sin distinguir mayúsculas ni acentos).
- Una película cuyos años se salen de su serie.
- Un hueco que se solapa con una película: entonces no es un hueco de la copia.
- `archivo.estado` distinto de `confirmado` o `deducido`.
- Un recuento sin `declarado: true`: el comando no estima ni supone.
- Un hueco sin causa, o con una causa que no es una de las tres.
- Imágenes abiertas sin el día en que se comprobó sin sesión.
- Un archivo titular sin estado, o con un estado que no es `confirmado` ni `deducido`.
- Una serie sin `procedencia`, sin `siguiente_paso`, o sin soporte y sin las palabras `sin soporte digital`.
- Un nombre de persona en cualquier nota (honorífico seguido de nombre propio: párroco, presbítero, don, doña,
  padre, fray, obispo, sacerdote). El Atlas no lleva nombres de personas: se escribe el papel, no el nombre.
- Un archivo deducido cuya ficha no diga que lo es: se comprueba ficha a ficha antes de escribir nada.
- El mapa no es JSON, o no se puede leer.

## Por qué así

Una ficha que declara «no comprobado» sirve; una que lo calla, no. Por eso el comando se niega a escribir una ficha
cuando el mapa no le da lo que necesita para ser honesta, en vez de rellenar el hueco con algo plausible.
