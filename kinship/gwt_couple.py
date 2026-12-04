#!/usr/bin/env python3
"""Kinship between two people, or between the spouses of every family, offline on a gwt-check dump.

For a couple it lists the common ancestors, the cousin degree and generations removed (from the closest
common ancestors) and the inbreeding coefficient a child of the two would have (the kinship coefficient, exact
fractions, recursive method over the birth parents). Command: `gwt-couple couple` and `gwt-couple couples`.
"""
import argparse
import csv
import sys
from fractions import Fraction

import gwt_collapse as C


def ranks(parents):
    """{id: generations above the person's oldest line}, founders 0. ValueError on a cycle."""
    out, state = {}, {}

    def visit(gid):
        if gid in out:
            return out[gid]
        if state.get(gid) == 'open':
            raise ValueError(f'{gid} is their own ancestor: fix the cycle first')
        state[gid] = 'open'
        mine = [visit(p) for p in parents.get(gid, (None, None)) if p in parents]
        out[gid] = 1 + max(mine) if mine else 0
        state[gid] = 'done'
        return out[gid]

    for gid in parents:
        visit(gid)
    return out


def ancestor_depths(parents, gid):
    """{ancestor id: fewest generations up}, the person at 0."""
    depths, level = {gid: 0}, [gid]
    while level:
        step = []
        for person in level:
            for parent in parents.get(person, (None, None)):
                if parent and parent in parents and parent not in depths:
                    depths[parent] = depths[person] + 1
                    step.append(parent)
        level = step
    return depths


def lowest_common(parents, a_depths, b_depths):
    """The common ancestors that are not an ancestor of another common ancestor."""
    common = set(a_depths) & set(b_depths)
    above = set()
    for gid in common:
        above |= set(ancestor_depths(parents, gid)) - {gid}
    return sorted(common - above)


def kinship(parents, rank):
    """A function phi(x, y): the probability that one gene of each is the same one, as an exact fraction."""
    memo = {}

    def phi(x, y):
        if x is None or y is None or x not in parents or y not in parents:
            return Fraction(0)
        key = (x, y) if x <= y else (y, x)
        if key in memo:
            return memo[key]
        if x == y:
            father, mother = parents[x]
            value = (1 + phi(father, mother)) / 2
        else:
            if rank[x] < rank[y]:
                x, y = y, x
            father, mother = parents[x]
            value = (phi(father, y) + phi(mother, y)) / 2
        memo[key] = value
        return value

    return phi


def relation(a, b):
    """(cousin degree, generations removed, label es, label en) for the closest common ancestor at a and b generations."""
    if a == 0 or b == 0:
        n = max(a, b)
        if n == 0:
            return None, 0, 'misma persona', 'same person'
        return None, n, f'linea directa, {n} generaciones', f'direct line, {n} generations'
    if a == b == 1:
        return None, 0, 'hermanos', 'siblings'
    low, high = min(a, b), max(a, b)
    if low == 1:
        return None, high - low, f'tio/sobrino, {high - 1} generaciones', f'uncle/niece line, {high - 1} generations'
    degree = low - 1
    return degree, high - low, f'primos de grado {degree}, {high - low} generaciones de diferencia', \
        f'cousins of degree {degree}, {high - low} generations removed'


def couple_facts(parents, rank, phi, a, b):
    """The facts about the pair a, b as a dict."""
    a_depths, b_depths = ancestor_depths(parents, a), ancestor_depths(parents, b)
    lowest = lowest_common(parents, a_depths, b_depths)
    facts = {'a': a, 'b': b, 'common': [(g, a_depths[g], b_depths[g]) for g in lowest],
             'phi': phi(a, b), 'kind': None}
    if lowest:
        best = min(lowest, key=lambda g: (a_depths[g] + b_depths[g], g))
        degree, removed, es, en = relation(a_depths[best], b_depths[best])
        if a_depths[best] == b_depths[best] == 1 and len(lowest) == 1:
            es, en = 'medio hermanos', 'half siblings'
        facts['kind'] = (degree, removed, es, en)
    return facts


def fraction_text(value):
    return f'{value.numerator}/{value.denominator}' if value else '0'


def check_ids(people, *ids):
    for gid in ids:
        if gid not in people:
            raise ValueError(f'{gid}: no such person in the dump')


def couple_rows(objects, people, pairs):
    """Facts for each (family id or '', a, b) of pairs."""
    _, parents = C.tree(objects)
    rank = ranks(parents)
    phi = kinship(parents, rank)
    return [dict(couple_facts(parents, rank, phi, a, b), family=fam) for fam, a, b in pairs]


def name_of(people, gid):
    return f"{gid} {people[gid]['name']}".strip()


def print_text(rows, people):
    for row in rows:
        head = f"{name_of(people, row['a'])} + {name_of(people, row['b'])}"
        if row.get('family'):
            head = f"{row['family']}  {head}"
        print(head)
        if not row['kind']:
            print('  no common ancestor in the dump')
            continue
        _, _, es, en = row['kind']
        print(f'  {en} ({es})')
        for gid, up_a, up_b in row['common']:
            print(f"  common ancestor {name_of(people, gid)}: {up_a} generations from the first, {up_b} from the second")
        print(f"  child inbreeding coefficient {fraction_text(row['phi'])} = {float(row['phi']) * 100:.4g}%")


def print_csv(rows, people):
    writer = csv.writer(sys.stdout, lineterminator='\n')
    writer.writerow(['family', 'a', 'a_name', 'b', 'b_name', 'degree', 'removed', 'relation_en', 'relation_es',
                     'common_ancestors', 'coefficient', 'percent'])
    for row in rows:
        degree, removed, es, en = row['kind'] or ('', '', '', '')
        common = ' '.join(f'{g}:{u}/{v}' for g, u, v in row['common'])
        writer.writerow([row.get('family', ''), row['a'], people[row['a']]['name'], row['b'], people[row['b']]['name'],
                         '' if degree is None else degree, removed, en, es, common, fraction_text(row['phi']),
                         f"{float(row['phi']) * 100:.4g}"])


def family_pairs(objects):
    """[(family id, father id, mother id)] for each family with both spouses."""
    ids = {p['handle']: p['gramps_id'] for p in objects['people']}
    pairs = []
    for fam in objects['families']:
        father, mother = ids.get(fam.get('father_handle')), ids.get(fam.get('mother_handle'))
        if father and mother:
            pairs.append((fam.get('gramps_id', ''), father, mother))
    return pairs


def run_couple(args):
    objects = C.load(args.dump)
    people, _ = C.tree(objects)
    check_ids(people, args.a, args.b)
    rows = couple_rows(objects, people, [('', args.a, args.b)])
    (print_csv if args.csv else print_text)(rows, people)
    return 0


def run_couples(args):
    objects = C.load(args.dump)
    people, _ = C.tree(objects)
    rows = couple_rows(objects, people, family_pairs(objects))
    if not args.every:
        rows = [r for r in rows if r['kind']]
    rows.sort(key=lambda r: (-r['phi'], r['family']))
    (print_csv if args.csv else print_text)(rows, people)
    sys.stderr.write(f'couples listed: {len(rows)}\n')
    return 0


def main(argv=None):
    parser = argparse.ArgumentParser(prog='gwt-couple', description=__doc__.split('\n\n')[0])
    sub = parser.add_subparsers(dest='cmd', required=True)
    cou = sub.add_parser('couple', help='kinship between two people')
    cou.add_argument('dump')
    cou.add_argument('a')
    cou.add_argument('b')
    cou.add_argument('--csv', action='store_true')
    cps = sub.add_parser('couples', help='kinship between the spouses of every family that has a common ancestor')
    cps.add_argument('dump')
    cps.add_argument('--every', action='store_true', help='also the couples with no common ancestor')
    cps.add_argument('--csv', action='store_true')
    args = parser.parse_args(argv)
    try:
        return run_couple(args) if args.cmd == 'couple' else run_couples(args)
    except (OSError, ValueError, KeyError) as exc:
        sys.stderr.write(f'gwt-couple: {exc}\n')
        return 2


if __name__ == '__main__':
    sys.exit(main())
