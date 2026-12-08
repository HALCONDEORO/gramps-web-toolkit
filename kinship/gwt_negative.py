#!/usr/bin/env python3
"""gwt-negative: when a search found nothing, how firm is the "nothing"? A negative is `firme` only when the acts
were read (OCR alone is not reading), the surname variants are named, the images read without error are as many as the range
names, the date is a real one, the result is a not-found value and nothing is left uncovered. Placeholders such as
-, n/a, 0 or ninguno count as empty.
Anything else is `PARCIAL`, with what is missing. Offline and read-only: it reads one TSV and prints.

  gwt-negative --negatives negatives.tsv [--json]

negatives.tsv has a header and the columns registro, rango, metodo, variantes, actos_leidos (si or no),
sin_error (images or pages read without error), fecha, no_cubierto and resultado. `no_cubierto` lists what the
search did not cover; empty means nothing was left out. A margin-only or OCR-only search has actos_leidos no, so it is
never firme. Exit 0 when it printed, 2 on bad input."""
import argparse, csv, datetime, json, re, sys, unicodedata

COLUMNS = ('registro', 'rango', 'metodo', 'variantes', 'actos_leidos', 'sin_error', 'fecha', 'no_cubierto', 'resultado')
EMPTY = {'', '-', '--', 'n/a', 'na', '0', 'no', 'ninguno', 'ninguna', 'none', 'nada', '?', 'tbd'}
NOT_FOUND = {'not found', 'no aparece', 'no consta', 'no encontrado', 'sin hallazgo', 'nothing found'}
READING = {'lectura', 'leido', 'manual', 'visual', 'reading', 'read'}
NOT_READING = ('sin lectura', 'sin leer', 'no lectura', 'no leido', 'not read', 'no reading', 'without reading', 'unread')


def fold(text):
    text = unicodedata.normalize('NFD', str(text or '').casefold())
    return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).split())


def read_rows(path):
    with open(path, newline='', encoding='utf-8') as fh:  # skipcq: PTC-W6004 - the file the user named
        reader = csv.DictReader(fh, delimiter='\t')
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f'{path}: missing columns {", ".join(missing)}')
        return [{c: (row.get(c) or '').strip() for c in COLUMNS} for row in reader]


def real(value):
    """A value somebody wrote, not a placeholder such as -, n/a, 0 or ninguno."""
    return fold(value) not in EMPTY


def image_count(rango):
    """How many images or pages the range names ('ims 1-90; 120-130' is 101, overlaps counted once), or None when it cannot be read."""
    text = str(rango)
    spans = re.findall(r'(\d+)\s*(?:-|a|to)\s*(\d+)', text)
    rest = re.sub(r'(\d+)\s*(?:-|a|to)\s*(\d+)', ' ', text)
    spans += [(n, n) for n in re.findall(r'\d+', rest)]
    if not spans or any(int(b) < int(a) for a, b in spans):
        return None
    merged = []
    for a, b in sorted((int(a), int(b)) for a, b in spans):
        if merged and a <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], b)
        else:
            merged.append([a, b])
    return sum(b - a + 1 for a, b in merged)


def judge(row):
    """('firme', []) or ('PARCIAL', [what is missing])."""
    why = []
    if fold(row['actos_leidos']) not in ('si', 'yes'):
        why.append('the acts were not read')
    why += [text for col, text in (('rango', 'no range of images or pages'), ('metodo', 'no method'),
                                   ('variantes', 'no surname variants named')) if not real(row[col])]
    words = set(re.findall(r'[a-z]+', fold(row['metodo'])))
    reads = bool(words & READING) and not any(p in fold(row['metodo']) for p in NOT_READING)
    if real(row['metodo']) and 'ocr' in words and not reads:
        why.append('the method is OCR only')
    total = image_count(row['rango']) if real(row['rango']) else None
    if real(row['rango']) and total is None:
        why.append('range cannot be verified')
    done = row['sin_error'].strip()
    if not done.isdigit() or int(done) == 0:
        why.append('no count of images read without error')
    elif total is not None and int(done) != total:
        why.append(f'{int(done)} of {total} images read without error')
    try:
        datetime.date.fromisoformat(row['fecha'])
    except ValueError:
        why.append('the date of the search is not a real YYYY-MM-DD date')
    if real(row['no_cubierto']):
        why.append('not covered: ' + row['no_cubierto'])
    if fold(row['resultado']) not in NOT_FOUND:
        why.append('the result is not a recognised not-found value')
    return ('PARCIAL' if why else 'firme'), why


def main(argv=None):
    ap = argparse.ArgumentParser(prog='gwt-negative', description=__doc__.split('\n')[0])
    ap.add_argument('--negatives', required=True)
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args(argv)
    try:
        rows = read_rows(args.negatives)
    except (OSError, ValueError) as exc:
        print(f'gwt-negative: {exc}', file=sys.stderr)
        return 2
    out = [dict(registro=r['registro'], verdict=judge(r)[0], missing=judge(r)[1]) for r in rows]
    if args.json:
        print(json.dumps(out, indent=2, sort_keys=True))
        return 0
    for o in out:
        print(f'{o["registro"]}\t{o["verdict"]}' + ''.join(f'\n  - {m}' for m in o['missing']))
    return 0


if __name__ == '__main__':
    sys.exit(main())
