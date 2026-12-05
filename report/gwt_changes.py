"""Offline, read-only notice of what changed in a tree between two dumps: counts per kind of object, the Gramps ids
of added and removed people, and the birth and death years that moved. Names are never printed and people who could
be living are only counted, never listed with dates."""
import json
import gwt_report as R
import gwt_estimated_years as E


def counts(old, new, kind):
    a, b = set(old[kind]), set(new[kind])
    changed = sum(1 for h in a & b if old[kind][h] != new[kind][h])
    return dict(added=len(b - a), removed=len(a - b), changed=changed)


def year_of_kind(T, person, kind):
    years = [y for e, y in E.own_events(T, person) if y and R.text_of(e.get('type')) == kind]
    return min(years) if years else None


def year_moves(old, new):
    """Deceased people whose birth or death year differs: (id, field, before, after)."""
    moves = []
    for handle, person in new['people'].items():
        before = old['people'].get(handle)
        if not before or not E.known_deceased(new, person, dict(birth={})):
            continue
        for kind in ('Birth', 'Death'):
            was, now = year_of_kind(old, before, kind), year_of_kind(new, person, kind)
            if was != now:
                moves.append(dict(person=person.get('gramps_id', handle), field=kind, before=was, after=now))
    return sorted(moves, key=lambda m: (m['person'], m['field']))


def ids(T, handles):
    return sorted(T['people'][h].get('gramps_id', h) for h in handles)


def report(old, new):
    a, b = set(old['people']), set(new['people'])
    added = [h for h in b - a if E.known_deceased(new, new['people'][h], dict(birth={}))]
    return dict(schema_version=1, scope='changes between two dumps; ids only, no names, living people only counted',
                counts={kind: counts(old, new, kind) for kind in R.CLASSES.values()},
                people_added_deceased=ids(new, added), people_added_other=len(b - a) - len(added),
                people_removed=ids(old, a - b), year_moves=year_moves(old, new))


def run(args):
    print(json.dumps(report(R.load(args.old), R.load(args.new)), ensure_ascii=False, indent=2))
    return 0
