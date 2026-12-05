"""Death-date incoherences for gwt-warn: death before birth, a birth after a parent died, a life too long."""


def death_years(objects):
    """{gramps id: death year} for the people whose death event has a year."""
    events = {e['handle']: e for e in objects.get('events', [])}
    out = {}
    for person in objects['people']:
        index = person.get('death_ref_index', -1)
        refs = person.get('event_ref_list', [])
        if index is None or not 0 <= index < len(refs):
            continue
        value = events.get(refs[index]['ref'], {}).get('date', {}).get('dateval') or [0, 0, 0, False]
        if value[2]:
            out[person['gramps_id']] = value[2]
    return out


def own_life(gid, people, deaths, max_age, make):
    born, died = people[gid]['birth'], deaths.get(gid)
    if not born or not died:
        return []
    if died < born:
        return [make('error', 'death-before-birth', gid, people, f'born {born}, died {died}')]
    if died - born > max_age:
        return [make('warn', 'life-too-long', gid, people, f'born {born}, died {died}: {died - born} years')]
    return []


def after_parent_death(gid, parents, people, deaths, make):
    """A child born after the mother died, or more than a year after the father died."""
    born = people[gid]['birth']
    father, mother = parents.get(gid, (None, None))
    out = []
    for parent, role, grace in ((father, 'father', 1), (mother, 'mother', 0)):
        died = deaths.get(parent)
        if born and died and born > died + grace:
            out.append(make('error', 'born-after-parent-death', gid, people,
                            f'born {born}, {role} {parent} died {died}'))
    return out


def check_deaths(people, parents, deaths, max_age, make):
    """The findings, built with `make(severity, code, id, people, detail)`."""
    out = []
    for gid in sorted(people):
        out.extend(own_life(gid, people, deaths, max_age, make))
        out.extend(after_parent_death(gid, parents, people, deaths, make))
    return out
