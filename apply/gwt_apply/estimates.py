"""The estimates a load leaves behind: the directs whose own act is missing, turned into the ops that write them.

A direct loaded from someone else's act (a child's baptism, a marriage) has no act of their own, so the tree has no
date for them and the fan stays white. The report modules already derive a year for each of them from the events
that do exist, with the rule written down; this turns those rows into `estimated_date` ops, so the same batch that
loads the person also writes the estimate, marked as an estimate and with its evidence named.
"""

from __future__ import annotations

RULING = "estimación automática al cargar"  # what the op's ruling says: this year is a rule's guess, not an act

# The way a rule bounds the year. A last event, a child born or a godchild still alive only says the person was alive
# that year, so the death comes after it; a godparent was alive at a baptism, so the birth comes before it. Anything
# else is a year the rule puts the fact at, and it goes as "about".
WAY_AFTER = {"last-event", "children-born", "padrino-alive"}
WAY_BEFORE = {"padrino", "event-25"}


def tree_from(objects: dict, classes: dict[str, str]) -> dict:
    """The shape the report modules read: one map per class keyed by handle, plus the Gramps id index. `classes`
    maps a Gramps class name to the dump's list name (`{"Person": "people", ...}`), so an apply snapshot and a dump
    both go in."""
    import gwt_report as R  # shipped with the wheel as a top-level module, like the two below

    # a dump keys its lists by name ("people"), an apply snapshot by class ("Person"): both go in
    T = {t: {o["handle"]: o for o in (objects.get(cls) if objects.get(cls) is not None else objects.get(t)) or []}
         for cls, t in classes.items()}
    T["_by_id"] = R.ids_index(T)
    T["_taken"] = ""
    T["_tree"] = ""
    return T


def rows(objects: dict, classes: dict[str, str], root: str, *, max_generation: int = 12) -> list[dict]:
    """One row per direct ancestor of `root`, birth and death, as `gwt report estimated-years` gives them. Private
    people are included: a long-deceased direct marked private is dated like any other (see estimated_date)."""
    import gwt_estimated_years as Y

    T = tree_from(objects, classes)
    return Y.report(T, R.person_handle(T, root), max_generation, include_private=True)["people"]


def ops(objects: dict, classes: dict[str, str], root: str, *, ref_of=None,
        max_generation: int = 12) -> list[dict]:
    """`estimated_date` ops for every direct whose birth or death is missing and a rule can bound.

    `ref_of(gramps_id)` says how the op names that person: the Gramps id for someone already in the tree, and
    `key:<key>` for someone the same batch creates. A person it returns None for is left out, because nothing can
    name them yet.
    """
    import gwt_estimated_years as Y
    import gwt_report as R

    T = tree_from(objects, classes)
    rows = Y.report(T, R.person_handle(T, root), max_generation, include_private=True)["people"]
    return _ops_from(T, rows, ref_of)


def ops_for(objects: dict, classes: dict[str, str], handles, *, ref_of=None) -> list[dict]:
    """`estimated_date` ops for the people named, created by the list or already in the tree.

    A load creates people whose own act is missing and who are nobody's direct ancestor, so the fan of a root never
    reached them. Their estimate comes from the same rules, over the same tree."""
    import gwt_estimated_years as Y

    T = tree_from(objects, classes)
    return _ops_from(T, Y.rows_for(T, handles, include_private=True), ref_of)


def _ops_from(T: dict, rows: list[dict], ref_of=None) -> list[dict]:
    """The `estimated_date` ops for the rows a rule could bound, with the rule and its evidence named."""
    import gwt_estimated_batch as B

    ref_of = ref_of or (lambda gid: gid)
    out = []
    for row in rows:
        person = T["people"].get(T["_by_id"].get(row["person"], (None, None))[1])
        if person is None:
            continue
        ref = ref_of(row["person"])
        if ref is None:
            continue
        for kind in ("birth", "death"):
            entry = row.get(kind) or {}
            if entry.get("cls") != "estimated":
                continue
            rule, year = entry["rule"], entry["year"]
            if kind == "death":  # the only act the person has does not bound the death: try the next rule
                rule, year = _next_death_rule(T, person, entry, rule, year)
                if rule is None:
                    continue
            way = "after" if rule in WAY_AFTER else "before" if rule in WAY_BEFORE else "about"
            out.append({"op": "estimated_date", "key": f"est-{row['person']}-{kind}", "ruling": RULING,
                        "person": ref, "vital": kind, "way": way, "year": year,
                        "rule": rule, "events": ", ".join(B.sources(T, person, rule))})
    return out


def _rests_on_the_only_act(T: dict, person: dict, rule: str, year: int) -> bool:
    """Whether an estimate at `year` rests on the only act the person has, which says nothing about the death.

    A burial is exempt: it is a death act itself, not a bound read off something else. The rest of the death rules
    read a year the person was alive, and with one act that year is all the tree knows."""
    import gwt_estimated_years as Y

    if rule == "burial":
        return False
    own = [y for _e, y in Y.own_events(T, person) if y]
    return len(own) == 1 and own[0] == year


def _next_death_rule(T: dict, person: dict, entry: dict, rule: str, year: int) -> tuple[str | None, int | None]:
    """The first death rule, in the order the report ranks them, whose year is not the only act the person has.

    The row keeps its estimate by falling through to the next rule instead of losing the death: a person with a
    baptism and a child born later gets the child's year, not nothing."""
    import gwt_estimated_years as Y

    cands = {r: y for r, y in (entry.get("candidates") or {rule: year}).items() if r in Y.DEATH_RULES}
    for candidate in Y.DEATH_RULES:
        if candidate in cands and not _rests_on_the_only_act(T, person, candidate, cands[candidate]):
            return candidate, cands[candidate]
    return None, None
