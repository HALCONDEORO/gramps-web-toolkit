# Spelling variants for the `new` check, and a per-shelfmark cache

`cross/variantes.py` has two small helpers. Both use only the standard library and do no network access.

## clasificar(name, already_known)

Compares a name with the "already known" list and returns `igual` (same text),
`variante` (differs only in spelling) or `nuevo` (no match).

`variante` is a hint. It means "check by hand", it never merges two people.
Covered: old forms (Joseph/Jose, Pasqual/Pascual, Ysabel/Isabel), accents, case,
particles (de, del, la), and x/g in surnames (Ximeno/Gimeno). Similar surnames such as
Lovar, Levar and Lobar stay different on purpose.

## CacheCota

A JSON file keyed by shelfmark (ark) and folio. `leer(cota, reader, folio)` calls the
reader only when the entry is missing, so an image is read once. A corrupt file is
treated as empty.

## Tests

`python3 .github/scripts/run_tests.py --only cross`. Mutant rows are in
`cross/mutants.d/variantes.txt`. All test data is invented.
