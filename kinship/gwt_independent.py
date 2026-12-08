#!/usr/bin/env python3
"""gwt-independent: how many independent acts stand behind a hypothesis. Two profiles of the same wedding (the
husband's index card and the wife's, or a parent's card that points at that wedding) are ONE clue, not two. A clue
from another relative's act, with another folio or act number, is another clue. Offline and read-only: it reads one
TSV and prints; it never touches a tree or a site.

  gwt-independent --clues clues.tsv [--json]

clues.tsv has a header and the columns hypothesis, ark, place, date, tipo, folio and nivel. `nivel` is acta (the act
was read) or indice (only the index card was seen). Clues of one hypothesis that share place, date and tipo are the
same act, unless both give a folio and the folios differ. A group that has no folio and only index cards is
printed as "independencia no comprobada" and does not count towards corroboration.

A hypothesis is `corroborada` with two or more independent, checked acts and `hipotesis` otherwise: duplicates
never lift a hypothesis to a certainty. Exit 0 when it printed, 2 on bad input."""
import argparse, csv, json, sys, unicodedata

COLUMNS = ('hypothesis', 'ark', 'place', 'date', 'tipo', 'folio', 'nivel')
NEED = 2


def fold(text):
    text = unicodedata.normalize('NFD', str(text or '').casefold())
    return ' '.join(''.join(c for c in text if not unicodedata.combining(c)).split())


def read_clues(path):
    with open(path, newline='', encoding='utf-8') as fh:  # skipcq: PTC-W6004 - the file the user named
        reader = csv.DictReader(fh, delimiter='\t')
        missing = [c for c in COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f'{path}: missing columns {", ".join(missing)}')
        return [{c: (row.get(c) or '').strip() for c in COLUMNS} for row in reader]


def same_act(a, b):
    if (fold(a['place']), fold(a['date']), fold(a['tipo'])) != (fold(b['place']), fold(b['date']), fold(b['tipo'])):
        return False
    return not (fold(a['folio']) and fold(b['folio']) and fold(a['folio']) != fold(b['folio']))


def group_acts(rows):
    groups = []
    for row in rows:
        for g in groups:
            if any(same_act(row, other) for other in g):
                g.append(row)
                break
        else:
            groups.append([row])
    return groups


def checked(group):
    return any(r['folio'] for r in group) or any(fold(r['nivel']) == 'acta' for r in group)


def judge(rows):
    out = {}
    for name in dict.fromkeys(r['hypothesis'] for r in rows):
        groups = group_acts([r for r in rows if r['hypothesis'] == name])
        firm = sum(1 for g in groups if checked(g))
        out[name] = {'verdict': 'corroborada' if firm >= NEED else 'hipotesis', 'clues': sum(len(g) for g in groups),
                     'acts': len(groups), 'checked': firm,
                     'groups': [{'arks': [r['ark'] for r in g], 'checked': checked(g)} for g in groups]}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(prog='gwt-independent', description=__doc__.split('\n')[0])
    ap.add_argument('--clues', required=True)
    ap.add_argument('--json', action='store_true')
    args = ap.parse_args(argv)
    try:
        result = judge(read_clues(args.clues))
    except (OSError, ValueError) as exc:
        print(f'gwt-independent: {exc}', file=sys.stderr)
        return 2
    if args.json:
        print(json.dumps(result, indent=2, sort_keys=True))
        return 0
    for name, info in result.items():
        print(f'{name}\t{info["verdict"]}\t{info["clues"]} clues, {info["acts"]} acts, {info["checked"]} checked')
        for g in info['groups']:
            print('  ' + ' + '.join(g['arks']) + ('' if g['checked'] else '  independencia no comprobada'))
    return 0


if __name__ == '__main__':
    sys.exit(main())
