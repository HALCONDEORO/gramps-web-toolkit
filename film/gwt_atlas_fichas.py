#!/usr/bin/env python3
"""gwt-atlas-fichas: turn a closed collection map into Atlas fichas, with the per-field audit filled in.

Every time a collection closes, the same work repeats by hand: one ficha per series in the Atlas schema, and an
audit that says which field is verified, with what source, and which one is only declared. The map already holds
that: the series and their years, the support (film or DGS identifier, or the words "sin soporte digital"), the
counts as the platform declares them, the gaps with their cause, the access checked without a session, the state
of the holding archive, and where the data comes from. This writes the fichas and the audit from it, offline,
stdlib only.

  gwt-atlas-fichas --mapa MAPA.json --out FICHAS.json [--auditoria AUDITORIA.md]

What it will not do:

- It does not estimate a count. A count is written only when the map declares it as declared by the platform; a
  series without a count comes out with no count.
- It does not guess why a year range has no film. Every gap carries its cause, and the ficha repeats it: a gap of
  the copy is not a gap of the archive, and "sin comprobar" is written as what it is.
- It does not invent the holding archive. The state travels as its own field, and a deduced archive says so in the
  ficha.
- It does not open a URL nobody has seen: an official URL, or an empty one with the reason written down.

One ficha per series, never one per film: the film inventory is the map's business and does not travel. It refuses,
with exit 2, the maps it cannot turn into an honest ficha: a missing place, municipality code, access or cotejo
date; a URL that is not https and has no reason to be empty; an access value it does not know; an access said to be
open without the day it was checked without a session; a deduced archive the map did not declare as deduced; a
series without act type, years, provenance or next step; a series with neither support nor the words "sin soporte
digital"; a count without "declarado"; a gap without a cause or with a cause it does not know; a gap over a film;
a film outside its series; two series with the same name. It writes nothing when it refuses.

The publication stays manual: this generates, a person or an agent reviews, and the Atlas PR still passes its own
audit and the access check without a session.
"""
import argparse
import json
import re
import sys

ACCESO = ('Imágenes abiertas', 'Visor o descarga enlazados', 'Solo ficha', 'Acceso no comprobado')

ARCHIVO_ESTADO = ('confirmado', 'deducido')

CAUSAS = ('hueco de la copia', 'hueco del archivo', 'sin comprobar')

PROCEDENCIA = ('inventario de película', 'catálogo del archivo', 'acta leída')

SIN_SOPORTE = 'sin soporte digital'

NIVEL_SERIE = 'Guía de serie parroquial'

NIVEL_FONDO = 'Fondo de reproducción'

FONDO_SERIE = 'Registros sacramentales'

ANIO = re.compile(r'^\d{3,4}$')

# An honorific followed by a capitalised word is a person's name, and the Atlas does not carry names of people.
NOMBRE = re.compile(r'\b(?i:p[áa]rroco|presb[íi]tero|don|do[ñn]a|padre|fray|obispo|sacerdote)\s+'
                    r'([A-ZÁÉÍÓÚÑ][a-záéíóúñ]+)')

DEDUCIDO = 'Archivo titular deducido' 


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


def mil(number):
    """A count with the Spanish thousands separator: 22034 reads as 22.034."""
    return f'{number:,}'.replace(',', '.')


def one_line(text):
    """Text with its line breaks flattened, so a note stays a note in the ficha."""
    return ' '.join((text or '').split())


def said(text):
    """The map's own words for a declared count, or None when it declares none."""
    return one_line(text) if isinstance(text, str) and text.strip() else None


def sin_nombres(texto, donde):
    """The text, refused when it names a person: the Atlas carries no names of people."""
    hit = NOMBRE.search(texto or '')
    if hit:
        raise ValueError(f'{donde} names a person ({hit.group(0)}): the Atlas carries no names of people, '
                         'so write the role and leave the name out')
    return texto


class Mapa:
    """A closed collection map, already checked: the fichas and the audit are written from it."""

    def __init__(self, data):
        if not isinstance(data, dict):
            raise ValueError('the map is not a JSON object')
        for field in ('municipio', 'ine', 'punto', 'provincia', 'codigo_territorio', 'acceso'):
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
        self.url = (data.get('url') or '').strip()
        self.url_motivo = one_line(data.get('url_motivo'))
        if self.url:
            if not self.url.startswith('https://'):
                raise ValueError(f'the url is not https: {self.url}')
        elif not self.url_motivo:
            raise ValueError('the map has no url and no reason for having none (url_motivo)')
        self.acceso = (data.get('acceso') or '').strip()
        if self.acceso not in ACCESO:
            raise ValueError(f'access {self.acceso!r} is not one of: {", ".join(ACCESO)}')
        comprobado = data.get('acceso_comprobado')
        if comprobado is not None and not isinstance(comprobado, dict):
            raise ValueError('acceso_comprobado is not a JSON object')
        self.acceso_comprobado = comprobado or {}
        sin_nombres(one_line(self.acceso_comprobado.get('nota')), 'acceso_comprobado: nota')
        self.sin_sesion = str(self.acceso_comprobado.get('sin_sesion') or '').strip()
        if self.sin_sesion and not re.match(r'^\d{4}-\d{2}-\d{2}$', self.sin_sesion):
            raise ValueError(f'the without-a-session date is not yyyy-mm-dd: {self.sin_sesion}')
        if self.acceso == 'Imágenes abiertas' and not self.sin_sesion:
            raise ValueError('access says the images are open, and the map does not say the day that was '
                             'checked without a session')
        self.fecha_cotejo = str(data.get('fecha_cotejo') or '').strip()
        if not re.match(r'^\d{4}-\d{2}-\d{2}$', self.fecha_cotejo or ''):
            raise ValueError('the map has no cotejo date (fecha_cotejo, yyyy-mm-dd)')
        archivo = data.get('archivo')
        if isinstance(archivo, str):
            raise ValueError('the archive state travels apart: give archivo as {"nombre": ..., "estado": ...}')
        if not isinstance(archivo, dict) or not (archivo.get('nombre') or '').strip():
            raise ValueError('the map has no archive name')
        self.archivo = archivo['nombre'].strip()
        self.archivo_estado = plain(archivo.get('estado'))
        if not self.archivo_estado:
            raise ValueError('the map does not say the state of the holding archive (confirmado or deducido)')
        if self.archivo_estado not in ARCHIVO_ESTADO:
            raise ValueError(f'archive state {self.archivo_estado!r} is not one of: {", ".join(ARCHIVO_ESTADO)}')
        coleccion = data.get('coleccion') or {}
        if not isinstance(coleccion, dict):
            raise ValueError('coleccion is not a JSON object')
        self.coleccion = coleccion
        self.siguiente_paso = one_line(data.get('siguiente_paso'))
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
            nombre = (row.get('serie') or row.get('tipo_acto') or '').strip()
            if not nombre:
                raise ValueError('a series has neither serie nor tipo_acto')
            if plain(nombre) in seen:
                raise ValueError(f'two series are called {nombre}')
            seen.add(plain(nombre))
            desde = anio(row.get('desde'), f'{nombre}: desde')
            hasta = anio(row.get('hasta'), f'{nombre}: hasta')
            if int(hasta) < int(desde):
                raise ValueError(f'{nombre}: hasta is before desde')
            procedencia = plain(row.get('procedencia'))
            if procedencia not in [plain(p) for p in PROCEDENCIA]:
                raise ValueError(f'{nombre}: the provenance of the data is missing or unknown '
                                 f'(one of: {", ".join(PROCEDENCIA)})')
            films = self._films(row, nombre, desde, hasta)
            gaps = self._gaps(row.get('huecos'), nombre)
            signatura = (row.get('signatura') or '').strip()
            if not signatura and not row.get('sin_cota'):
                raise ValueError(f'{nombre}: no signatura and the map does not declare there is none (sin_cota)')
            siguiente = one_line(row.get('siguiente_paso')) or self.siguiente_paso
            if not siguiente:
                raise ValueError(f'{nombre}: the map has no next step (siguiente_paso)')
            out.append({
                'serie': nombre,
                'desde': desde,
                'hasta': hasta,
                'nivel': (row.get('nivel') or NIVEL_SERIE).strip(),
                'signatura': signatura,
                'sin_cota': bool(row.get('sin_cota')) or not signatura,
                'procedencia': next(p for p in PROCEDENCIA if plain(p) == procedencia),
                'films': films,
                'sin_soporte': not films,
                'huecos': gaps,
                'nota': sin_nombres(one_line(row.get('nota')), f'{nombre}: nota'),
                'identidad': sin_nombres(one_line(row.get('identidad')), f'{nombre}: identidad'),
                'siguiente_paso': siguiente,
            })
        return out

    def _films(self, row, serie, desde, hasta):
        rows = row.get('peliculas')
        if rows is None:
            if plain(row.get('soporte')) != plain(SIN_SOPORTE):
                raise ValueError(f'{serie}: the map gives neither a film and DGS identifier nor the words '
                                 f'"{SIN_SOPORTE}"')
            return []
        if not isinstance(rows, list) or not rows:
            raise ValueError(f'{serie}: peliculas is not a list of films')
        films = []
        for film in rows:
            if not isinstance(film, dict):
                raise ValueError(f'{serie}: a film is not a JSON object')
            ident = (film.get('film') or film.get('dgs') or '').strip()
            if not ident:
                raise ValueError(f'{serie}: a film has neither film nor dgs identifier')
            first = anio(film.get('desde'), f'{serie}: film desde')
            last = anio(film.get('hasta'), f'{serie}: film hasta')
            if int(last) < int(first):
                raise ValueError(f'{serie}: a film ends before it starts')
            if int(first) < int(desde) or int(last) > int(hasta):
                raise ValueError(f'{serie}: a film ({first}-{last}) falls outside the series')
            count = film.get('imagenes')
            if count is not None:
                if not isinstance(count, int) or count < 1:
                    raise ValueError(f'{serie}: a film has no valid image count')
                if not film.get('declarado'):
                    raise ValueError(f'{serie}: a count that the map does not declare as declared by the '
                                     'platform (set declarado: true, or leave the count out)')
            films.append({'desde': first, 'hasta': last, 'imagenes': count,
                          'declarado': bool(film.get('declarado')),
                          'medido': bool(film.get('medido'))})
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
            causa = plain(row.get('causa'))
            if not causa:
                raise ValueError(f'{serie}: the gap {first}-{last} has no cause')
            if causa not in [plain(c) for c in CAUSAS]:
                raise ValueError(f'{serie}: the gap {first}-{last} has cause {causa!r}, which is not one of: '
                                 f'{", ".join(CAUSAS)}')
            gaps.append({'desde': first, 'hasta': last,
                         'causa': next(c for c in CAUSAS if plain(c) == causa)})
        return gaps

    def _fondo(self, row):
        if row is None:
            return None
        if not isinstance(row, dict):
            raise ValueError('fondo is not a JSON object')
        desde = anio(row.get('desde'), 'fondo: desde')
        hasta = anio(row.get('hasta'), 'fondo: hasta')
        return {'desde': desde, 'hasta': hasta, 'signatura': (row.get('signatura') or '').strip(),
                'nota': sin_nombres(one_line(row.get('nota')), 'fondo: nota')}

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
            for gap in serie['huecos']:
                if self.hueco_en_serie(serie, gap['desde'], gap['hasta']):
                    out.append((serie['serie'], gap['desde'], gap['hasta']))
        return out

    def imagenes(self, serie):
        return sum(f['imagenes'] for f in serie['films'] if f['imagenes'])

    def medido(self, serie):
        films = [f for f in serie['films'] if f['imagenes']]
        return bool(films) and all(f['medido'] for f in films)

    def archivo_nota(self):
        if self.archivo_estado == 'confirmado':
            return ''
        return (f'{DEDUCIDO} de la colección y de la ficha de catálogo; no confirmado con la diócesis: dato de '
                'inventario de película, pendiente de confirmar con el archivo.')

    def acceso_nota(self):
        note = one_line(self.acceso_comprobado.get('nota'))
        if note and self.sin_sesion:
            return f'Comprobado sin sesión el {self.sin_sesion}: {note}'
        if note:
            return f'Comprobado sin sesión: {note}'
        if self.sin_sesion:
            return f'Comprobado sin sesión el {self.sin_sesion}.'
        return ''

    def url_nota(self):
        if self.url:
            return ''
        return f'Sin URL: {self.url_motivo}.'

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

    def gap_texto(self, gap):
        first, last, causa = gap['desde'], gap['hasta'], gap['causa']
        if causa == 'hueco de la copia':
            return (f'Sin película en esta colección: {first}-{last}. El hueco es de la COPIA digital, no del '
                    'archivo: no hay película de esos años aquí, no que la parroquia no tenga libro.')
        if causa == 'hueco del archivo':
            return (f'Sin película en esta colección: {first}-{last}. El hueco es DEL ARCHIVO: esos años no se '
                    'conservan según el mapa.')
        return (f'Sin película en esta colección: {first}-{last}. La causa no está comprobada: puede ser de la '
                'copia o del archivo, y el mapa no lo afirma.')

    def recuento_texto(self, serie):
        """The count as the map declares it, or nothing at all: a count is never estimated."""
        films = [f for f in serie['films'] if f['imagenes']]
        if not films:
            return ''
        total = self.imagenes(serie)
        when = ', '.join(f"{f['desde']}-{f['hasta']}" for f in films)
        kind = ('medido imagen a imagen' if self.medido(serie)
                else 'declarado por la plataforma, no medido imagen a imagen')
        return f'{len(films)} películas ({when}); {mil(total)} imágenes ({kind}).'

    def ficha(self, serie):
        """One ficha in the Atlas schema for one series, with the note built from the map and its states."""
        parts = []
        if serie['identidad']:
            parts.append(serie['identidad'])
        if serie['sin_soporte']:
            parts.append('Sin soporte digital en esta colección.')
        count = self.recuento_texto(serie)
        if count:
            parts.append(count)
        parts.extend(self.gap_texto(gap) for gap in serie['huecos'])
        if serie['nota']:
            parts.append(serie['nota'])
        if serie['sin_cota']:
            parts.append('Sin cota de archivo conocida: no consta catálogo oficial en línea de esta parroquia.')
        for extra in (self.archivo_nota(), self.acceso_nota(), self.url_nota()):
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
            'archivo_estado': self.archivo_estado,
            'procedencia': serie['procedencia'],
            'siguiente_paso': serie['siguiente_paso'],
        }
        if not self.url:
            ficha['url_motivo'] = self.url_motivo
        return ficha

    def ficha_fondo(self):
        """The reproduction fund: one ficha for the whole collection, never one per film."""
        if self.fondo is None:
            return None
        total = sum(self.imagenes(s) for s in self.series)
        films = sum(len([f for f in s['films'] if f['imagenes']]) for s in self.series)
        parts = [f'Copia digital de los libros de la parroquia de {self.punto} ({self.municipio}).']
        if total:
            medido = all(self.medido(serie) for serie in self.series if serie['films'])
            kind = 'medidas imagen a imagen' if medido else 'cifra declarada por la plataforma'
            parts.append(f'{mil(total)} imágenes en {films} películas de esta parroquia, {kind}.')
        if self.fondo['nota']:
            parts.append(self.fondo['nota'])
        for extra in (self.archivo_nota(), self.acceso_nota(), self.url_nota()):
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
            'archivo_estado': self.archivo_estado,
            'procedencia': 'inventario de película',
            'siguiente_paso': self.siguiente_paso or 'Abrir la colección y consultar la disponibilidad de cada carrete.',
        }
        if not self.url:
            ficha['url_motivo'] = self.url_motivo
        return ficha

    def fichas(self):
        out = []
        fondo = self.ficha_fondo()
        if fondo is not None:
            out.append(fondo)
        out.extend(self.ficha(serie) for serie in self.series)
        for ficha in out:
            if ficha['archivo_estado'] == 'deducido' and DEDUCIDO not in ficha['nota']:
                raise ValueError(f'{ficha["serie"]}: the archive is deduced and the ficha does not say so')
            sin_nombres(ficha['nota'], f'{ficha["serie"]}: nota')
        return out

    # -- the audit -------------------------------------------------------------------------------------------

    def auditoria(self):
        access_state = (f'Comprobado sin sesión el {self.sin_sesion}' if self.sin_sesion
                        else '**No comprobado sin sesión**')
        lines = [
            f'# Auditoría por campo — {self.punto} ({self.municipio})',
            '',
            f'Fecha de cotejo: {self.fecha_cotejo}. Generada con `gwt-atlas-fichas` desde el mapa cerrado de la '
            'colección. La publicación no es automática: la revisión y la comprobación sin sesión siguen siendo un '
            'paso aparte.',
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
            f'| acceso | {self.acceso} | {access_state} |',
            f'| url | {self.url or "(vacía)"} | {self.url or "**Sin URL: " + self.url_motivo + "**"} |',
            '',
        ]
        for serie in self.series:
            gaps = ', '.join(f"{g['desde']}-{g['hasta']} ({g['causa']})" for g in serie['huecos']) or 'Ninguno'
            lines += [
                f'## {serie["serie"]} {serie["desde"]}-{serie["hasta"]}',
                '',
                '| Campo | Valor | Estado |',
                '|---|---|---|',
                f'| nivel | {serie["nivel"]} | Del mapa |',
                f'| procedencia | {serie["procedencia"]} | Del mapa |',
                f'| películas | {len(serie["films"]) if not serie["sin_soporte"] else "sin soporte digital"} | Del mapa |',
                f'| imágenes | {mil(self.imagenes(serie)) if self.imagenes(serie) else "(sin recuento declarado)"} | {"Medidas imagen a imagen" if self.medido(serie) else "**Declaradas, no medidas**"} |',
                f'| huecos | {gaps} | La causa es la que declara el mapa |',
                f'| signatura | {serie["signatura"] or "(sin cota declarada)"} | {"Del mapa" if serie["signatura"] else "**Sin cota conocida**"} |',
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
                f'| imágenes | {mil(sum(self.imagenes(s) for s in self.series))} | {"Medidas imagen a imagen" if all(self.medido(x) for x in self.series if x["films"]) else "Declaradas por la plataforma"} |',
                '',
            ]
        lines += [
            '## Lo que NO va al Atlas',
            '',
            '- El inventario de películas: queda en el mapa, no en las fichas.',
            '- Nombres de personas: el comando se niega a escribir una ficha cuando un tratamiento (párroco, '
            'presbítero, don, doña, padre, fray, obispo, sacerdote) va seguido de un nombre propio. Si la nota '
            'nombra a alguien de otra forma, esta auditoría no lo garantiza: la revisión antes de publicar lo mira.',
            '- Referencias de actas concretas: si el mapa las trae en `identidad` o `nota`, viajan tal cual. No es '
            'este comando quien las quita: el mapa es el que falla, y la revisión antes de publicar lo mira.',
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
            print(f'gwt-atlas-fichas: {first[0]}: the gap {first[1]}-{first[2]} overlaps a film, so it is not a '
                  'gap of the copy', file=sys.stderr)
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
