"""Offline, read-only batch of estimated birth years for every deceased person without a dated Birth, in the
tree and not only among the direct ancestors. One row per person: the year, a range, the rule, a confidence and
the Gramps ids it came from, so whoever writes can apply it as a marked estimate. Nothing here writes to a tree."""
import json
from pathlib import Path
import gwt_report as R
import gwt_estimated_years as E

RULE_CONFIDENCE = {'baptism': ('high', 0, 1), 'age-in-act': ('high', 1, 1), 'siblings': ('medium', 5, 5),
                   'marriage-25': ('medium', 7, 7), 'child-25': ('low', 20, 10), 'parents-30': ('low', 15, 15),
                   'padrino': ('low', 45, 0), 'event-25': ('low', 10, 10),
                   # the death side: a burial is a death act; the last event, a child born or a godchild still alive
                   # only bound it from below, so they are as wide as the widest birth rule
                   'burial': ('high', 0, 1), 'last-event': ('low', 10, 10), 'children-born': ('medium', 5, 5),
                   'padrino-alive': ('low', 45, 0)}
MIN_PARENT_GAP = 14
# Which side of the year the fact falls on, as the `estimated_date` op of a load writes it: a last event, a child born
# or a godchild still alive only says the person was alive that year (the death comes after); a godparent was alive at
# a baptism (the birth comes before). Anything else is a year the rule puts the fact at, and it goes as "about".
WAY_AFTER = {'last-event', 'children-born', 'padrino-alive'}
WAY_BEFORE = {'padrino', 'event-25'}


def kind_of(event):
    return R.text_of(event.get('type'))


def gid(item):
    return item.get('gramps_id') or item.get('handle')


def event_ids(T, people, types):
    found = [(y, gid(e)) for p in people for e, y in E.own_events(T, p) if y and kind_of(e) in types]
    return [i for _, i in sorted(found)]


def marriage_ids(T, person):
    found = []
    for fh in person.get('family_list') or []:
        for ref in (T['families'].get(fh) or {}).get('event_ref_list') or []:
            event = T['events'].get(ref.get('ref'))
            if event and kind_of(event) == 'Marriage' and R.year_of(event):
                found.append((R.year_of(event), gid(event)))
    return [i for _, i in sorted(found)]


def median_ids(T, people, types):
    """One event per person, the earliest dated one, as born_years counts them; then the one or two events in the
    middle of that sorted list give the median year."""
    found = []
    for p in people:
        own = sorted((y, gid(e)) for e, y in E.own_events(T, p) if y and kind_of(e) in types)
        if own:
            found.append(own[0])
    found.sort()
    mid = {(len(found) - 1) // 2, len(found) // 2}
    return [found[i][1] for i in sorted(mid)] if found else []


def sources(T, person, rule, *, evidence=None):
    """Gramps ids of the events behind the rule: the person's own, or the relatives' birth or baptism events."""
    if rule == 'age-in-act':
        selected = E.age_with_event(T, person, evidence=evidence)
        return [gid(selected[2])] if selected and selected[0] else []
    born = ('Birth',) + E.BAPTISM_TYPES
    ids = {'baptism': lambda: event_ids(T, [person], E.BAPTISM_TYPES),
           'siblings': lambda: median_ids(T, E.siblings(T, person), born),
           'child-25': lambda: event_ids(T, E.children(T, person), born),
           'parents-30': lambda: event_ids(T, E.parents(T, person), ('Birth',)),
           'padrino': lambda: [gid(e) for e, _ in sorted(E.godparent_events(T, person), key=lambda p: p[1])],
           'marriage-25': lambda: marriage_ids(T, person)}
    anything = tuple(kind_of(e) for e, y in E.own_events(T, person) if y)
    return ids.get(rule, lambda: event_ids(T, [person], anything))()


def conflict(T, person, year):
    """Why a derived year cannot hold: after an own dated event, fewer than 14 years after a dated parent, after
    the father's death, too late for a dated child, or more than a lifespan before the burial."""
    own = [y for _, y in E.own_events(T, person) if y]
    if own and year > min(own):
        return 'after-own-event'
    for p in E.parents(T, person):
        born = E.dated(T, p, ('Birth',))
        if born and year - min(born) < MIN_PARENT_GAP:
            return 'parent-too-close'
    dad = E.father(T, person)
    gone = E.dated(T, dad, ('Death',) + E.BURIAL_TYPES) if dad else []
    if gone and year > min(gone) + E.POSTHUMOUS_YEARS:
        return 'after-father-death'
    kids = E.born_years(T, E.children(T, person))
    if kids and year > min(kids) - MIN_PARENT_GAP:
        return 'after-child-birth'
    burial = E.dated(T, person, E.BURIAL_TYPES)
    if burial and min(burial) - year > E.MAX_AGE:
        return 'too-old-at-burial'
    return None


def has_undated_birth(T, person):
    return any(kind_of(e) == 'Birth' and not y for e, y in E.own_events(T, person))


def has_undated_death(T, person):
    return any(kind_of(e) == 'Death' and not y for e, y in E.own_events(T, person))


def has_undated(T, person, vital):
    return has_undated_birth(T, person) if vital == 'birth' else has_undated_death(T, person)


def rests_on_the_only_act(T, person, rule, year):
    """Whether an estimate at `year` rests on the only act the person has, which says nothing about the death.

    A burial is exempt: it is a death act itself, not a bound read off something else. The rest of the death rules
    read a year the person was alive, and with one act that year is all the tree knows: a baptism of 1870 would give
    "after 1870" as if the person had outlived it."""
    if rule == 'burial':
        return False
    own = [y for _e, y in E.own_events(T, person) if y]
    return len(own) == 1 and own[0] == year


def _first_rule_that_holds(T, person, cands, rules, vital):
    """The first rule by the order of `rules` whose year is not the only act the person has: the row keeps its
    estimate by falling through to the next rule instead of losing it."""
    cands = dict(cands)
    while True:
        chosen = E.first_rule(cands, rules)
        if not chosen or vital != 'death' or not rests_on_the_only_act(T, person, chosen[0], chosen[1]):
            return chosen, cands
        cands.pop(chosen[0], None)


def person_entry(T, person, vital='birth'):
    """One row for this person's `vital`, or None: no date of that kind, no rule that bounds it, or still possibly
    living (an estimate is never written for someone who may be alive, of either year)."""
    if person.get('private'):
        return None
    if vital == 'birth':
        if E.date_class(T, person, 'Birth') != 'none':
            return None
        cands_fn, rules = E.birth_candidates, E.BIRTH_RULES
    else:
        if E.date_class(T, person, 'Death') != 'none':
            return None
        cands_fn, rules = E.death_candidates, E.DEATH_RULES
    evidence = E.RowEvidence(T, person)
    cands = cands_fn(T, person, evidence=evidence)
    chosen, cands = _first_rule_that_holds(T, person, cands, rules, vital)
    if not chosen:
        return None
    rule, year = chosen
    # the gate of the possibly living needs a birth year: the dated one, or the one a rule gives
    birth_year = year if vital == 'birth' else (E.first_rule(E.birth_candidates(T, person, evidence=evidence),
                                                           E.BIRTH_RULES) or (None, None))[1]
    if not E.known_deceased(T, person, dict(birth=dict(year=birth_year))):
        return None  # possibly living: no estimate of either year, and the writer would refuse a death in the CSV
    conf, low, high = RULE_CONFIDENCE[rule]
    act = E.age_with_event(T, person, evidence=evidence) if rule == 'age-in-act' else None
    age, act_year = (act[1], act[0]) if act else (None, None)
    why = conflict(T, person, year) if vital == 'birth' else None
    way = 'after' if rule in WAY_AFTER else 'before' if rule in WAY_BEFORE else 'about'
    row = dict(person=gid(person), vital=vital, year=year, way=way, range=[year - low, year + high], rule=rule,
               confidence='conflict' if why else conf, conflict=why,
               action='fill-date' if has_undated(T, person, vital) else 'create-event',
               age=age, act_year=act_year,
               sources=sources(T, person, rule, evidence=evidence),
               others={r: y for r, y in cands.items() if r != rule})
    row['birth_year' if vital == 'birth' else 'death_year'] = year  # the name the report had before `vital`
    return row


RANKS = {'conflict': 0, 'low': 1, 'medium': 2, 'high': 3}


def report(T, min_confidence='low', vital='birth'):
    """All rows at or above min_confidence (low keeps everything, conflicts included); counts follow the filter.

    `vital` is birth, death or both: the same rules give a year for a missing birth and for a missing death, and the
    writer fills both. `by_confidence` and `by_rule` count every row in the selection; `kinds` splits them."""
    if min_confidence not in RANKS or min_confidence == 'conflict':
        raise ValueError('--min-confidence is low, medium or high')
    if vital not in ('birth', 'death', 'both'):
        raise ValueError('--vital is birth, death or both')
    kinds = ('birth', 'death') if vital == 'both' else (vital,)
    rows = [r for kind in kinds for r in (person_entry(T, p, kind) for p in T['people'].values()) if r]
    rows = [r for r in rows if min_confidence == 'low' or RANKS[r['confidence']] >= RANKS[min_confidence]]
    rows.sort(key=lambda r: (r['person'], r['vital']))
    by_conf, by_rule = {}, {}
    for r in rows:
        by_conf[r['confidence']] = by_conf.get(r['confidence'], 0) + 1
        by_rule[r['rule']] = by_rule.get(r['rule'], 0) + 1
    return dict(schema_version=2, vital=vital,
                scope='estimated birth and death years, deceased people with no dated act of that kind; never a fact',
                min_confidence=min_confidence, total_people=len(T['people']),
                covered=len(rows), by_confidence=by_conf, by_rule=by_rule,
                kinds={kind: sum(1 for r in rows if r['vital'] == kind) for kind in kinds},
                rules=dict(birth={r: E.RULE_TEXT[r] for r in E.BIRTH_RULES},
                           death={r: E.RULE_TEXT[r] for r in E.DEATH_RULES}),
                rows=rows)


def death_act_year(T, person):
    """Year of a dated Death event that carries a citation, or None."""
    years = [y for e, y in E.own_events(T, person) if y and kind_of(e) == 'Death' and e.get('citation_list')]
    return min(years) if years else None


def _vital_of(row):
    """birth unless the row says otherwise: the report wrote `birth_year` alone before `vital` existed."""
    return row.get('vital') or ('death' if row.get('death_year') and not row.get('birth_year') else 'birth')


def _year_of(row):
    return row.get('year') or row.get('birth_year') or row.get('death_year')


def server_rows(T, rows, max_year=1920):
    """Rows the writer accepts: a cited Death dated up to max_year, and a source event; conflicts stay out."""
    by_id = {gid(p): p for p in T['people'].values()}
    out = []
    for r in rows:
        if not r['sources'] or r['confidence'] == 'conflict':
            continue
        if _vital_of(r) == 'birth':  # a birth read from an age in an act is checked against that act's death year
            year = death_act_year(T, by_id[r['person']])
            if not year or year > max_year:
                continue
        out.append(r)
    return out


def csv_batches(rows, size=40):
    """CSV text per batch of at most size rows: person, field, year, rule, supporting event id, and the age and the
    death year the age-in-act rule read, so whoever applies the estimate can check the subtraction."""
    lines = ['id_persona,campo,anio_estimado,regla,id_evento,edad,anio_muerte']
    out = []
    for i in range(0, len(rows), size):
        body = [f"{r['person']},{_vital_of(r).capitalize()},{_year_of(r)},{r['rule']},{r['sources'][0]},"
                f"{r.get('age') or ''},{r.get('act_year') or ''}" for r in rows[i:i + size]]
        out.append('\n'.join(lines + body) + '\n')
    return out


def run(args):
    T = R.load(R.local_path(args.dump))
    result = report(T, args.min_confidence, getattr(args, 'vital', 'both'))
    if args.csv_dir:
        for old in sorted(Path(args.csv_dir).glob('lote-*.csv')):
            old.unlink()
        for n, text in enumerate(csv_batches(server_rows(T, result['rows'])), 1):
            with open(f'{args.csv_dir}/lote-{n:03d}.csv', 'w', encoding='utf-8') as fh:  # skipcq: PTC-W6004
                fh.write(text)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0
