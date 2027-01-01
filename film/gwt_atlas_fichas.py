#!/usr/bin/env python3
"""gwt-atlas-fichas: turn a closed collection map into Atlas fichas, with the per-field audit filled in.

Every time a collection closes, the same work repeats by hand: one ficha per series in the Atlas schema, and an
audit that says which field is verified, with what source, and which one is only declared. The map already holds
that: the series, their years, the films and their image counts, the gaps, the access checked without a session,
and how the place was proved. This writes the fichas and the audit from it, offline, stdlib only.

  gwt-atlas-fichas --mapa MAPA.json --out FICHAS.json [--auditoria AUDITORIA.md]

One ficha per series, never one per film: the film inventory is the map's business and does not travel. A gap in
the map is a gap of the copy and the ficha says so; it never reads as a gap of the archive. A count is declared by
the platform unless the map says it was measured. The holding archive is written as deduced unless the map marks
it confirmed, and then the ficha says it is pending confirmation.

It refuses, with exit 2, the maps it cannot turn into an honest ficha: a missing place or municipality code, a
URL that is not https, an access value it does not know, a series without years, a film whose years fall outside
its series, a gap that overlaps a film, two series with the same name, or an archive state it cannot read. It
writes nothing when it refuses.

The publication stays manual: this generates, a person or an agent reviews, and the Atlas PR still passes its own
audit and the access check without a session.
"""
import argparse
import json
import re
import sys

ACCESO = ('Imágenes abiertas', 'Visor o descarga enlazados', 'Solo ficha', 'Acceso no comprobado')

ARCHIVO_ESTADO = ('confirmado', 'deducido')

NIVEL_SERIE = 'Guía de serie parroquial'

NIVEL_FONDO = 'Fondo de reproducción'

FONDO_SERIE = 'Registros sacramentales'

ANIO = re.compile(r'^\d{3,4}$')


def plain(text):
    """Lowercase, unaccented text, for comparing labels a person typed."""
    text = (text or '').strip().lower()
    for a, b in (('á', 'a'), ('é', 'e'), ('í', 'i'), ('ó', 'o'), ('ú', 'u'), ('ü', 'u'), ('ñ', 'n')):
        text = text.replace(a, b)
    return text


def anio(value, field):
    """A four-digit year as text, or a refusal."""
    text = str(value or '').strip()
    if not ANIO.match(text):
        raise ValueError(f'{field} is not a year: {text or "(empty)"}')
    return text


def one_line(text):
    """Text with its line breaks flattened, so a note stays a note in the ficha."""
    return ' '.join((text or '').split())


class Mapa:
    """A closed collection map, already checked: the fichas and the audit are written from it."""

    def __init__(self, data):
        if not isinstance(data, dict):
            raise ValueError('the map is not a JSON object')
        for field in ('municipio', 'ine', 'punto', 'provincia', 'codigo_territorio', 'url', 'acceso'):
            value = data.get(field)
            if not isinstance(value, str) or not value.strip():
                raise ValueError(f'the map has no {field}')
        self.municipio = data['municipio'].strip()
        self.ine = data['ine'].strip()
        if not re.match(r'^\d{5}$', self.ine):
            raise ValueError(f'the municipality code is not five digits: {self.ine}')
        self.punto = data['punto'].strip()
        self.provincia = data['provincia'].strip()
        self.codigo_territorio = data['codigo_territorio'].strip()
        if not re.match(r'^\d{2}$', self.codigo_territorio):
            raise ValueError(f'the territory code is not two digits: {self.codigo_territorio}')
        self.url = data['url'].strip()
        if not self.url.startswith('https://'):
            raise ValueError(f'the url is not https: {self.url}')
        self.acceso = data['acceso'].strip()
        if self.acceso not in ACCESO:
            raise ValueError(f'access {self.acceso!r} is not one of: {", ".join(ACCESO)}')
        self.fecha_cotejo = str(data.get('fecha_cotejo') or '').strip()
        if self.fecha_cotejo and not re.match(r'^\d{4}-\d{2}-\d{2}$', self.fecha_cotejo):
            raise ValueError(f'the cotejo date is not yyyy-mm-dd: {self.fecha_cotejo}')
        archivo = data.get('archivo')
        if isinstance(archivo, str):
            archivo = {'nombre': archivo, 'estado': 'deducido'}
        if not isinstance(archivo, dict) or not (archivo.get('nombre') or '').strip():
            raise ValueError('the map has no archive name')
        self.archivo = archivo['nombre'].strip()
        self.archivo_estado = plain(archivo.get('estado') or 'deducido')
        if self.archivo_estado not in ARCHIVO_ESTADO:
            raise ValueError(f'archive state {self.archivo_estado!r} is not one of: {", ".join(ARCHIVO_ESTADO)}')
        comprobado = data.get('acceso_comprobado')
        if comprobado is not None and not isinstance(comprobado, dict):
            raise ValueError('acceso_comprobado is not a JSON object')
        self.acceso_comprobado = comprobado or {}
        coleccion = data.get('coleccion') or {}
        if not isinstance(coleccion, dict):
            raise ValueError('coleccion is not a JSON object')
        self.coleccion = coleccion
        self.series = self._series(data.get('series'))
        self.fondo = self._fondo(data.get('fondo'))

    def _series(self, rows):
        if not isinstance(rows, list) or not rows:
            raise ValueError('the map has no series')
        out = []
        seen = set()
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError('a series is not a JSON object')
            nombre = (row.get('serie') or '').strip()
            if not nombre:
                raise ValueError('a series has no name')
            if plain(nombre) in seen:
                raise ValueError(f'two series are called {nombre}')
            seen.add(plain(nombre))
            desde = anio(row.get('desde'), f'{nombre}: desde')
            hasta = anio(row.get('hasta'), f'{nombre}: hasta')
            if int(hasta) < int(desde):
                raise ValueError(f'{nombre}: hasta is before desde')
            films = self._films(row.get('peliculas'), nombre, desde, hasta)
            gaps = self._gaps(row.get('huecos'), nombre)
            out.append({
                'serie': nombre,
                'desde': desde,
                'hasta': hasta,
                'nivel': (row.get('nivel') or NIVEL_SERIE).strip(),
                'signatura': (row.get('signatura') or '').strip(),
                'films': films,
                'huecos': gaps,
                'nota': one_line(row.get('nota')),
                'identidad': one_line(row.get('identidad')),
            })
        return out

    def _films(self, rows, serie, desde, hasta):
        if rows is None:
            return []
        if not isinstance(rows, list):
            raise ValueError(f'{serie}: peliculas is not a list')
        films = []
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError(f'{serie}: a film is not a JSON object')
            first = anio(row.get('desde'), f'{serie}: film desde')
            last = anio(row.get('hasta'), f'{serie}: film hasta')
            if int(last) < int(first):
                raise ValueError(f'{serie}: a film ends before it starts')
            if int(first) < int(desde) or int(last) > int(hasta):
                raise ValueError(f'{serie}: a film ({first}-{last}) falls outside the series')
            count = row.get('imagenes')
            if count is not None and (not isinstance(count, int) or count < 1):
                raise ValueError(f'{serie}: a film has no valid image count')
            films.append({'desde': first, 'hasta': last, 'imagenes': count,
                          'medido': bool(row.get('medido'))})
        return films

    def _gaps(self, rows, serie):
        if rows is None:
            return []
        if not isinstance(rows, list):
            raise ValueError(f'{serie}: huecos is not a list')
        gaps = []
        for row in rows:
            if not isinstance(row, dict):
                raise ValueError(f'{serie}: a gap is not a JSON object')
            first = anio(row.get('desde'), f'{serie}: hueco desde')
            last = anio(row.get('hasta'), f'{serie}: hueco hasta')
            if int(last) < int(first):
                raise ValueError(f'{serie}: a gap ends before it starts')
            gaps.append((first, last))
        return gaps

    def _fondo(self, row):
        if row is None:
            return None
        if not isinstance(row, dict):
            raise ValueError('fondo is not a JSON object')
        desde = anio(row.get('desde'), 'fondo: desde')
        hasta = anio(row.get('hasta'), 'fondo: hasta')
        return {'desde': desde, 'hasta': hasta, 'signatura': (row.get('signatura') or '').strip(),
                'nota': one_line(row.get('nota'))}

    # -- what the fichas say ---------------------------------------------------------------------------------

    def hueco_en_serie(self, serie, first, last):
        """True when the gap covers years a film of that series already holds: a gap cannot overlap a film."""
        for film in serie['films']:
            if int(first) <= int(film['hasta']) and int(film['desde']) <= int(last):
                return True
        return False

    def gaps_that_overlap(self):
        out = []
        for serie in self.series:
            for first, last in serie['huecos']:
                if self.hueco_en_serie(serie, first, last):
                    out.append((serie['serie'], first, last))
        return out

    def imagenes(self, serie):
        return sum(f['imagenes'] for f in serie['films'] if f['imagenes'])

    def medido(self, serie):
        films = [f for f in serie['films'] if f['imagenes']]
        return bool(films) and all(f['medido'] for f in films)

    def archivo_nota(self):
        if self.archivo_estado == 'confirmado':
            return ''
        return ('Archivo titular DEDUCIDO, no confirmado con el archivo: dato de inventario de película, '
                'pendiente de confirmar con el archivo.')

    def acceso_nota(self):
        note = one_line(self.acceso_comprobado.get('nota'))
        day = str(self.acceso_comprobado.get('sin_sesion') or '').strip()
        if note and day:
            return f'Comprobado sin sesión el {day}: {note}'
        if note:
            return f'Comprobado sin sesión: {note}'
        return ''

    def coleccion_texto(self):
        name = (self.coleccion.get('plataforma') or 'FamilySearch').strip()
        ident = (self.coleccion.get('id') or '').strip()
        ficha = (self.coleccion.get('ficha') or '').strip()
        if not ident:
            return name
        text = f'{name}, colección {ident}'
        if ficha:
            text += f' (ficha de catálogo {ficha})'
        return text

    def ficha(self, serie):
        """One ficha in the Atlas schema for one series, with the note built from the map and its states."""
        parts = []
        if serie['identidad']:
            parts.append(serie['identidad'])
        films = [f for f in serie['films'] if f['imagenes']]
        if films:
            when = ', '.join(f"{f['desde']}-{f['hasta']}" for f in films)
            total = self.imagenes(serie)
            kind = 'medido imagen a imagen' if self.medido(serie) else 'declarado por la plataforma, no medido imagen a imagen'
            parts.append(f'{len(films)} películas ({when}); {total} imágenes ({kind}).')
        for first, last in serie['huecos']:
            parts.append(f'Sin película en esta colección: {first}-{last}. El hueco es de la copia digital, '
                         'no del archivo: no hay película de esos años aquí, no que la parroquia no tenga libro.')
        if serie['nota']:
            parts.append(serie['nota'])
        if not serie['signatura']:
            parts.append('Sin cota de archivo conocida: no consta catálogo oficial en línea de esta parroquia.')
        for extra in (self.archivo_nota(), self.acceso_nota()):
            if extra:
                parts.append(extra)
        ficha = {
            'municipio': self.municipio,
            'ine': self.ine,
            'punto': self.punto,
            'serie': serie['serie'],
            'desde': serie['desde'],
            'hasta': serie['hasta'],
            'nivel': serie['nivel'],
            'signatura': serie['signatura'],
            'acceso': self.acceso,
            'url': self.url,
            'nota': ' '.join(parts),
            'fecha_cotejo': self.fecha_cotejo,
            'precision_fecha': 'anual',
            'provincia': self.provincia,
            'codigo_territorio': self.codigo_territorio,
            'relacion_territorial': 'municipio de la ficha',
            'fecha_apta_para_filtro': True,
            'archivo': self.archivo,
            'siguiente_paso': 'Confirmar con el archivo titular la cota y el corte de la serie.',
        }
        if self.archivo_estado == 'deducido':
            ficha['archivo_deducido'] = True
        return ficha

    def ficha_fondo(self):
        """The reproduction fund: one ficha for the whole collection, never one per film."""
        if self.fondo is None:
            return None
        total = sum(self.imagenes(s) for s in self.series)
        parts = [f'Copia digital de los libros de la parroquia de {self.punto} ({self.municipio}).']
        if total:
            parts.append(f'{total} imágenes en {sum(len([f for f in s["films"] if f["imagenes"]]) for s in self.series)} '
                         'películas de esta parroquia, cifra declarada por la plataforma.')
        if self.fondo['nota']:
            parts.append(self.fondo['nota'])
        for extra in (self.archivo_nota(), self.acceso_nota()):
            if extra:
                parts.append(extra)
        ficha = {
            'municipio': self.municipio,
            'ine': self.ine,
            'punto': self.punto,
            'serie': FONDO_SERIE,
            'desde': self.fondo['desde'],
            'hasta': self.fondo['hasta'],
            'nivel': NIVEL_FONDO,
            'signatura': self.fondo['signatura'] or self.coleccion_texto(),
            'acceso': self.acceso,
            'url': self.url,
            'nota': ' '.join(parts),
            'fecha_cotejo': self.fecha_cotejo,
            'precision_fecha': 'anual',
            'provincia': self.provincia,
            'codigo_territorio': self.codigo_territorio,
            'relacion_territorial': 'municipio de la ficha',
            'fecha_apta_para_filtro': True,
            'archivo': self.archivo,
            'siguiente_paso': 'Abrir la colección y consultar la disponibilidad de cada carrete.',
        }
        if self.archivo_estado == 'deducido':
            ficha['archivo_deducido'] = True
        return ficha

    def fichas(self):
        out = []
        fondo = self.ficha_fondo()
        if fondo is not None:
            out.append(fondo)
        out.extend(self.ficha(serie) for serie in self.series)
        return out

    # -- the audit -------------------------------------------------------------------------------------------

    def auditoria(self):
        lines = [
            f'# Auditoría por campo — {self.punto} ({self.municipio})',
            '',
            f'Fecha de cotejo: {self.fecha_cotejo or "(sin fecha)"}. Generada con `gwt-atlas-fichas` desde el mapa '
            'cerrado de la colección. La publicación no es automática: la revisión y la comprobación sin sesión '
            'siguen siendo un paso aparte.',
            '',
            '## Campos comunes',
            '',
            '| Campo | Valor | Estado |',
            '|---|---|---|',
            f'| municipio | {self.municipio} | Del mapa |',
            f'| ine | {self.ine} | Código administrativo |',
            f'| punto | {self.punto} | Del mapa, con la prueba de identidad de cada serie |',
            f'| provincia | {self.provincia} | Del mapa |',
            f'| codigo_territorio | {self.codigo_territorio} | Del mapa |',
            f'| archivo | {self.archivo} | {"Confirmado con el archivo" if self.archivo_estado == "confirmado" else "**Deducido, no confirmado**"} |',
            f'| acceso | {self.acceso} | {"Comprobado sin sesión el " + str(self.acceso_comprobado.get("sin_sesion")) if self.acceso_comprobado.get("sin_sesion") else "**No comprobado sin sesión**"} |',
            f'| url | {self.url} | Del mapa |',
            '',
        ]
        for serie in self.series:
            lines += [
                f'## {serie["serie"]} {serie["desde"]}-{serie["hasta"]}',
                '',
                '| Campo | Valor | Estado |',
                '|---|---|---|',
                f'| nivel | {serie["nivel"]} | Del mapa |',
                f'| películas | {len(serie["films"])} | {"Medidas" if self.medido(serie) else "Declaradas por la plataforma"} |',
                f'| imágenes | {self.imagenes(serie)} | {"Medidas imagen a imagen" if self.medido(serie) else "**Declaradas, no medidas**"} |',
                f'| huecos | {", ".join(f"{a}-{b}" for a, b in serie["huecos"]) or "Ninguno"} | Huecos de la COPIA, no del archivo |',
                f'| signatura | {serie["signatura"] or "(vacía)"} | {"Del mapa" if serie["signatura"] else "**Sin cota conocida**"} |',
                f'| rango | {serie["desde"]}-{serie["hasta"]} | De serie, no cobertura medida |',
                '',
            ]
        if self.fondo is not None:
            lines += [
                f'## {FONDO_SERIE} {self.fondo["desde"]}-{self.fondo["hasta"]}',
                '',
                '| Campo | Valor | Estado |',
                '|---|---|---|',
                f'| nivel | {NIVEL_FONDO} | Copia digital, no el original |',
                f'| signatura | {self.fondo["signatura"] or self.coleccion_texto()} | Del mapa |',
                f'| imágenes | {sum(self.imagenes(s) for s in self.series)} | Declaradas por la plataforma |',
                '',
            ]
        lines += [
            '## Lo que NO va al Atlas',
            '',
            '- El inventario de películas: queda en el mapa, no en las fichas.',
            '- Nombres de personas y referencias de actas concretas.',
            '',
        ]
        return '\n'.join(lines)


def load(path):
    try:
        with open(path, encoding='utf-8') as fh:  # skipcq: PTC-W6004
            return json.load(fh)
    except OSError as exc:
        print(f'gwt-atlas-fichas: cannot read the map: {exc}', file=sys.stderr)
        return None
    except ValueError as exc:
        print(f'gwt-atlas-fichas: the map is not JSON: {exc}', file=sys.stderr)
        return None


def main(argv=None):
    p = argparse.ArgumentParser(prog='gwt-atlas-fichas', allow_abbrev=False,
                                description='Write the Atlas fichas of a closed collection map, and its audit.')
    p.add_argument('--mapa', required=True, metavar='FILE', help='the closed collection map (JSON)')
    p.add_argument('--out', required=True, metavar='FILE', help='where the fichas (JSON list) are written')
    p.add_argument('--auditoria', metavar='FILE', help='where the per-field audit (Markdown) is written')
    args = p.parse_args(argv)
    data = load(args.mapa)
    if data is None:
        return 2
    try:
        mapa = Mapa(data)
        overlaps = mapa.gaps_that_overlap()
        if overlaps:
            first = overlaps[0]
            print(f'gwt-atlas-fichas: {first[0]}: the gap {first[1]}-{first[2]} overlaps a film, so it is not a gap '
                  'of the copy', file=sys.stderr)
            return 2
        fichas = mapa.fichas()
        audit = mapa.auditoria()
    except ValueError as exc:
        print(f'gwt-atlas-fichas: {exc}', file=sys.stderr)
        return 2
    try:
        with open(args.out, 'w', encoding='utf-8') as fh:
            json.dump(fichas, fh, ensure_ascii=False, indent=2)
            fh.write('\n')
        if args.auditoria:
            with open(args.auditoria, 'w', encoding='utf-8') as fh:
                fh.write(audit)
                fh.write('\n')
    except OSError as exc:
        print(f'gwt-atlas-fichas: cannot write the output: {exc}', file=sys.stderr)
        return 2
    print(f'{len(fichas)} fichas\t{args.out}' + (f'\tauditoría {args.auditoria}' if args.auditoria else ''))
    return 0


if __name__ == '__main__':
    sys.exit(main())
