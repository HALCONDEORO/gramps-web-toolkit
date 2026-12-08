#!/usr/bin/env python3
"""gwt-negative: when a search found nothing, how firm is the "nothing"? A negative is `firme` only when the acts
were read, the surname variants are named, nothing is left uncovered and the record of the search is complete.
Anything else is `PARCIAL`, with what is missing. Offline and read-only: it reads one TSV and prints.

  gwt-negative --negatives negatives.tsv [--json]

negatives.tsv has a header and the columns registro, rango, metodo, variantes, actos_leidos (si or no),
sin_error (images or pages read without error), fecha, no_cubierto and resultado. `no_cubierto` lists what the
search did not cover; empty means nothing was left out. A margin-only or OCR-only search has actos_leidos no, so it is
never firme. Exit 0 when it printed, 2 on bad input."""
import argparse, csv, json, sys, unicodedata

COLUMNS = ('registro', 'rango', 'metodo', 'variantes', 'actos_leidos', 'sin_error', 'fecha', 'no_cubierto', 'resultado')
NEEDED = (('rango', 'no range of images or pages'), ('metodo', 'no method'), ('variantes', 'no surname variants named'),
          ('sin_error', 'no count of images read without error'), ('fecha', 'no date of the search'))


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


def judge(row):
    """('firme', []) or ('PARCIAL', [what is missing])."""
    why = []
    if fold(row['actos_leidos']) not in ('si', 'yes'):
        why.append('the acts were not read')
    why += [text for col, text in NEEDED if not row[col]]
    if row['no_cubierto']:
        why.append('not covered: ' + row['no_cubierto'])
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
