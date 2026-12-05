"""gwt-dispensas: find the dispensations and kinship impediments written in a sheet of transcribed acts, offline.

A marriage act that says the couple were related ("dispensa de consanguinidad en tercer grado", "con dispensa de
segundo con tercero") names a shared ancestor the tree may not have yet: the degree says how far up to look. This
scans every text cell of a TSV (marriage sheet, transcription notes) for those words and lists the rows that
carry them, with the kind, the degree and the snippet. It reads the sheet and nothing else: no tree, no network.

    gwt-dispensas --rows acts.tsv [--json]

The TSV has a header. Any column can hold the text; the columns groom/novio, bride/novia, child/hijo, date/fecha,
book/libro, image/imagen and ark, when present, say which act it is. Kinds: consanguinity, affinity,
dispensation, impediment (spiritual kinship counts as affinity). Degrees: first to fifth, written as words, as
"2o", "2.o" or "2\u00ba", alone or as a pair ("tercero con cuarto"). Standard library only. Exit 1 when it lists a
row, 0 when none, 2 on bad input.
"""
import argparse, csv, json, re, sys

from gwt_clues import fold

KINDS = (('consanguinity', re.compile(r'consanguinidad|consanguineo|parentesco(?! espiritual)')),
         ('affinity', re.compile(r'afinidad|parentesco espiritual')),
         ('dispensation', re.compile(r'dispensa')),
         ('impediment', re.compile(r'impedimento')))
ORDINALS = {'primer': 1, 'primero': 1, 'segundo': 2, 'tercer': 3, 'tercero': 3, 'cuarto': 4, 'quinto': 5,
            '1': 1, '2': 2, '3': 3, '4': 4, '5': 5}
ORD = r'(primer[o]?|segundo|tercer[o]?|cuarto|quinto|(?<!\d)[1-5](?:\.?o\b|\u00ba))'
DEGREE = re.compile(rf'{ORD}(?:\s+(?:con|y|con el)\s+{ORD})?')
CONTEXT = re.compile(r'grado|dispensa|consanguinidad|afinidad|parentesco')
ID_COLUMNS = ('groom', 'bride', 'child', 'date', 'book', 'image', 'ark')
ALIASES = {'groom': ('groom', 'novio'), 'bride': ('bride', 'novia'), 'child': ('child', 'hijo', 'hija', 'nombre'),
           'date': ('date', 'fecha'), 'book': ('book', 'libro'), 'image': ('image', 'imagen', 'vue'), 'ark': ('ark',)}


def kinds_in(folded):
    return [name for name, rx in KINDS if rx.search(folded)]


def number(word):
    key = re.sub(r'[^0-9a-z]', '', word)
    return ORDINALS.get(key[:1] if key[:1].isdigit() else key)


def degrees_in(folded):
    """The degrees named in a cell that has a kinship word: a list of (a, b) pairs, b None when one degree is named."""
    out = []
    for m in DEGREE.finditer(folded):
        a, b = m.groups()
        first = number(a)
        second = number(b) if b else None
        if first:
            out.append((first, second))
    return out


def snippet(text, width=80):
    folded = fold(text)
    m = CONTEXT.search(folded)
    start = max(0, (m.start() if m else 0) - 20)
    return ' '.join(text.split())[start:start + width]


def read_rows(path):
    with open(path, encoding='utf-8', newline='') as f:  # skipcq: PTC-W6004 - a command line tool reads the file its user names
        rd = csv.DictReader(f, delimiter='\t')
        if not rd.fieldnames:
            raise ValueError(f'{path}: empty file')
        rows = list(rd)
    if not rows:
        raise ValueError(f'{path}: a header but no rows')
    return rd.fieldnames, rows


def identify(fields, row):
    out = {}
    for col in fields:
        for canon, names in ALIASES.items():
            if fold(col) in names and row.get(col):
                out[canon] = row[col].strip()
    return out


def scan(fields, rows):
    """One entry per row whose text cells name a dispensation or a kinship impediment."""
    out = []
    for n, row in enumerate(rows, 2):
        found, degrees, texts = set(), [], []
        for col in fields:
            cell = row.get(col) or ''
            folded = fold(cell)
            hit = kinds_in(folded)
            if hit:
                found.update(hit)
                degrees += degrees_in(folded)
                texts.append(snippet(cell))
        if found:
            out.append(dict(line=n, kinds=sorted(found), degrees=sorted(set(degrees), key=lambda d: (d[0], d[1] or 0)),
                            snippet=' | '.join(texts), **identify(fields, row)))
    return out


def label(degree):
    return f'{degree[0]}-{degree[1]}' if degree[1] else str(degree[0])


def line(item):
    who = ' x '.join(x for x in (item.get('groom'), item.get('bride')) if x) or item.get('child', '')
    where = ' '.join(x for x in (item.get('book'), item.get('image')) if x)
    return '\t'.join((str(item['line']), who, item.get('date', ''), where, ','.join(item['kinds']),
                      ','.join(label(d) for d in item['degrees']), item['snippet']))


def main(argv=None):
    ap = argparse.ArgumentParser(prog='gwt-dispensas', description=__doc__.split('\n\n')[0])
    ap.add_argument('--rows', required=True)
    ap.add_argument('--json', action='store_true')
    a = ap.parse_args(argv)
    try:
        fields, rows = read_rows(a.rows)
    except (OSError, ValueError) as e:
        print(f'gwt-dispensas: {e}', file=sys.stderr)
        return 2
    got = scan(fields, rows)
    if a.json:
        print(json.dumps(got, ensure_ascii=False, indent=1))
    else:
        for item in got:
            print(line(item))
    return 1 if got else 0


if __name__ == '__main__':
    sys.exit(main())
