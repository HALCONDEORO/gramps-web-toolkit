"""Offline inventory of event and document gaps; no image interpretation."""
from collections import Counter, deque
import hashlib
import json
from pathlib import Path
import sys

from .dates import kind
from .person import _clean_id, _hidden
from .tree import BadInput, load

KINDS = {'birth': 'nacimiento', 'baptism': 'bautismo', 'christening': 'bautismo',
         'marriage': 'matrimonio', 'death': 'defuncion', 'burial': 'entierro'}
PERSON = ('nacimiento', 'bautismo', 'defuncion', 'entierro')
LEVELS = {'pista': 1, 'indice': 2, 'original_cotejado': 3}


def _typed_id(value, prefix):
    clean = _clean_id(value)
    return clean if (clean.startswith(prefix) and clean[1:].isascii() and clean[1:].isdigit()) else ''


def _visible(objects, prefix):
    ids = {handle: _typed_id(obj.get('gramps_id'), prefix) for handle, obj in objects.items()}
    counts = Counter(ids.values())
    return {handle: obj for handle, obj in objects.items()
            if ids[handle] and counts[ids[handle]] == 1 and not _hidden(obj)}


def _refs(values):
    return (v for v in values if isinstance(v, str)) if isinstance(values, list) else ()


def _safe_kind(value):
    return kind(value) if isinstance(value, (str, dict)) else ''


def scope(people, families, root):
    if not root:
        return {h: None for h in people}, set(families)
    matches = [h for h, p in people.items() if p['gramps_id'] == root]
    if len(matches) != 1:
        raise ValueError('invalid root')
    root, = matches
    gen, found, todo = {root: 0}, set(), deque([root])
    while todo:
        h = todo.popleft()
        for fh in _refs(people[h].get('parent_family_list')):
            f = families.get(fh)
            if f is None:
                continue
            child_refs = f.get('child_ref_list')
            for c in child_refs if isinstance(child_refs, list) else ():
                if _hidden(c) or c.get('ref') != h:
                    continue
                for role, rel in (('father_handle', 'frel'), ('mother_handle', 'mrel')):
                    parent = f.get(role)
                    if _safe_kind(c.get(rel)) != 'birth' or not isinstance(parent, str) or parent not in people:
                        continue
                    found.add(fh)
                    if parent not in gen:
                        gen[parent] = gen[h] + 1
                        todo.append(parent)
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
        if not _typed_id(event, 'E'):
            raise ValueError('invalid event')
        if not _typed_id(citation, 'C'):
            raise ValueError('invalid citation')
        if not isinstance(level, str) or level not in LEVELS or (event, citation) in result:
            raise ValueError('invalid or duplicate evidence')
        result[event, citation] = level
    return result


def _event_row(e, attached, reviewed):
    if 'citation_list' not in e or e['citation_list'] == []:
        return {'evento': e['gramps_id'], 'estado': 'sin_cita'}
    levels = [reviewed[e['gramps_id'], c] for c in attached if (e['gramps_id'], c) in reviewed]
    state = max(levels, key=LEVELS.get) if levels else 'no_verificada'
    return {'evento': e['gramps_id'], 'estado': state}


def _group(events, attached, o, keys, role, reviewed):
    groups = {k: [] for k in keys}
    refs = o.get('event_ref_list', [])
    unknown = not isinstance(refs, list)
    for ref in refs if isinstance(refs, list) else ():
        if _hidden(ref):
            unknown = True
            continue
        if _safe_kind(ref.get('role')) != role:
            continue
        handle = ref.get('ref')
        event = events.get(handle) if isinstance(handle, str) else None
        if event is None:
            unknown = True
            continue
        key = KINDS.get(_safe_kind(event.get('type')))
        if key in groups:
            row = _event_row(event, attached[event['gramps_id']], reviewed)
            if row not in groups[key]:
                groups[key].append(row)
    for key, entries in groups.items():
        if not entries:
            entries.append({'estado': 'no_verificada' if unknown else 'sin_evento'})
    return groups


def _safe_partners(family, people):
    return all(parent is None or parent == '' or (isinstance(parent, str) and parent in people)
               for parent in (family.get('father_handle'), family.get('mother_handle')))


def _citation_source_ok(citation, sources):
    source = citation.get('source_handle')
    return isinstance(source, str) and source in sources


def report(tree, root, reviewed):
    if tree.partial:
        raise ValueError('incomplete dump')
    people = _visible(tree.objs['people'], 'I')
    families = {h: f for h, f in _visible(tree.objs['families'], 'F').items() if _safe_partners(f, people)}
    events = _visible(tree.objs['events'], 'E')
    sources = _visible(tree.objs['sources'], 'S')
    citations = {h: c['gramps_id'] for h, c in _visible(tree.objs['citations'], 'C').items()
                 if _citation_source_ok(c, sources)}
    attached = {e['gramps_id']: {citations[h] for h in _refs(e.get('citation_list')) if h in citations}
                for e in events.values()}
    for event, citation in reviewed:
        if event not in attached or citation not in attached[event]:
            raise ValueError('evidence is not attached to this event')
    gen, family_ids = scope(people, families, root)
    return {
        'personas': [dict(persona=people[h]['gramps_id'], generacion=gen[h],
                     documentos=_group(events, attached, people[h], PERSON, 'primary', reviewed)) for h in gen],
        'parejas': [dict(pareja=f['gramps_id'], documentos=_group(events, attached, f, ('matrimonio',), 'family', reviewed))
                    for h, f in families.items() if h in family_ids],
    }


def arguments(parser):
    parser.add_argument('volcado')
    parser.add_argument('--directos', metavar='ID', help='include this person and biological ancestors')
    parser.add_argument('--evidencia', help='local human-reviewed evidence manifest')


def run(args):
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
