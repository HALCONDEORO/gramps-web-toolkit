"""Offline inventory of event and document gaps; no image interpretation."""
import argparse
from collections import deque
import hashlib
import json
from pathlib import Path
import re
import sys

from .dates import kind
from .tree import BadInput, load

KINDS = {'birth': 'nacimiento', 'baptism': 'bautismo', 'christening': 'bautismo',
         'marriage': 'matrimonio', 'death': 'defuncion', 'burial': 'entierro'}
PERSON = ('nacimiento', 'bautismo', 'defuncion', 'entierro')
LEVELS = {'pista': 1, 'indice': 2, 'original_cotejado': 3}


def scope(tree, root):
    people, families = (tree.objs[k] for k in ('people', 'families'))
    if not root:
        return {h: None for h, p in people.items() if not p.get('private')}, {
            h for h, f in families.items() if not f.get('private')}
    matches = [h for h, p in people.items() if p.get('gramps_id') == root and not p.get('private')]
    if len(matches) != 1:
        raise ValueError('invalid root')
    root, = matches
    gen, found, todo = {root: 0}, set(), deque([root])
    while todo:
        h = todo.popleft()
        for fh in people[h].get('parent_family_list') or []:
            f = families.get(fh)
            if not f or f.get('private'):
                continue
            for c in f.get('child_ref_list') or []:
                if c.get('private') or c.get('ref') != h:
                    continue
                for role, rel in (('father_handle', 'frel'), ('mother_handle', 'mrel')):
                    p = f.get(role)
                    if kind(c.get(rel)) != 'birth' or p not in people or people[p].get('private'):
                        continue
                    found.add(fh)
                    if p not in gen:
                        gen[p] = gen[h] + 1
                        todo.append(p)
    return gen, found


def evidence(path, digest):
    if not path:
        return {}
    data = json.loads(Path(path).read_text(encoding='utf-8'))
    if not isinstance(data, dict) or set(data) != {'dump_sha256', 'revisiones'} or data['dump_sha256'] != digest:
        raise ValueError('invalid or stale evidence manifest')
    if not isinstance(data['revisiones'], list):
        raise ValueError('invalid evidence rows')
    result = {}
    for row in data['revisiones']:
        if not isinstance(row, dict) or set(row) != {'evento', 'cita', 'nivel'}:
            raise ValueError('invalid evidence row')
        event, citation, level = (row[k] for k in ('evento', 'cita', 'nivel'))
        if not isinstance(event, str) or not re.fullmatch(r'E[0-9]+', event):
            raise ValueError('invalid event')
        if not isinstance(citation, str) or not re.fullmatch(r'C[0-9]+', citation):
            raise ValueError('invalid citation')
        if not isinstance(level, str) or level not in LEVELS or (event, citation) in result:
            raise ValueError('invalid or duplicate evidence')
        result[event, citation] = level
    return result


def _event_row(tree, e, reviewed):
    citations = tree.objs['citations']
    if not e.get('citation_list'):
        return {'evento': e['gramps_id'], 'estado': 'sin_cita'}
    public = [citations[c]['gramps_id'] for c in e['citation_list'] if c in citations and not citations[c].get('private')]
    levels = [reviewed[e['gramps_id'], c] for c in public if (e['gramps_id'], c) in reviewed]
    state = max(levels, key=LEVELS.get) if levels else 'no_verificada'
    return {'evento': e['gramps_id'], 'estado': state}


def _group(tree, o, keys, role, reviewed):
    groups = {k: [] for k in keys}
    events, unknown = tree.objs['events'], False
    for ref in o.get('event_ref_list') or []:
        if kind(ref.get('role')) != role:
            continue
        event = events.get(ref.get('ref'))
        if not event or ref.get('private') or event.get('private'):
            unknown = True
            continue
        key = KINDS.get(kind(event.get('type')))
        if key in groups:
            row = _event_row(tree, event, reviewed)
            if row not in groups[key]:
                groups[key].append(row)
    for key, entries in groups.items():
        if not entries:
            entries.append({'estado': 'no_verificada' if unknown else 'sin_evento'})
    return groups


def report(tree, root, reviewed):
    if tree.partial:
        raise ValueError('incomplete dump')
    people, families, events, citations = (tree.objs[k] for k in ('people', 'families', 'events', 'citations'))
    by_event = {o.get('gramps_id'): o for o in events.values() if not o.get('private')}
    by_citation = {o.get('gramps_id'): h for h, o in citations.items() if not o.get('private')}
    for event, citation in reviewed:
        if event not in by_event or citation not in by_citation or by_citation[citation] not in (by_event[event].get('citation_list') or []):
            raise ValueError('evidence is not attached to this event')
    gen, family_ids = scope(tree, root)
    return {
        'personas': [dict(persona=people[h]['gramps_id'], generacion=gen[h],
                     documentos=_group(tree, people[h], PERSON, 'primary', reviewed)) for h in gen],
        'parejas': [dict(pareja=f['gramps_id'], documentos=_group(tree, f, ('matrimonio',), 'family', reviewed))
                    for h, f in families.items() if h in family_ids and
                    not any(people.get(f.get(k), {}).get('private') for k in ('father_handle', 'mother_handle'))],
    }


def main(argv):
    parser = argparse.ArgumentParser(prog='gwt-check documentos', description=__doc__)
    parser.add_argument('volcado')
    parser.add_argument('--directos', metavar='ID', help='include this person and biological ancestors')
    parser.add_argument('--evidencia', help='local human-reviewed evidence manifest')
    args = parser.parse_args(argv)
    try:
        path = Path(args.volcado)
        digest = hashlib.sha256(path.read_bytes()).hexdigest()
        tree = load(args.volcado)
        if hashlib.sha256(path.read_bytes()).hexdigest() != digest:
            raise ValueError('dump changed during read')
        out = report(tree, args.directos, evidence(args.evidencia, digest))
    except (OSError, ValueError, BadInput, KeyError, TypeError):
        print('gwt-check documentos: volcado o evidencia no válidos', file=sys.stderr)
        return 2
    print(json.dumps(out, ensure_ascii=False))
    return 0
