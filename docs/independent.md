# gwt-independent

A hypothesis about a relative is worth only as many acts as stand behind it. The same wedding is often indexed twice (the husband's card and the wife's card have different ARKs), and a parent's card can point at that same wedding. Those are one clue. `gwt-independent` counts the acts, not the profiles. It reads one TSV, offline and read-only, and never touches a tree or a site.

Standard library only. Run it as `gwt-independent` once installed, or `python3 kinship/gwt_independent.py`.

```sh
gwt-independent --clues clues.tsv [--json]
```

## What it takes

A TSV with a header and the columns `hypothesis`, `ark`, `place`, `date`, `tipo`, `folio` and `nivel`. `nivel` is `acta` when the act itself was read and `indice` when only the index card was seen.

## How it counts

- Clues of one hypothesis with the same place, date and tipo (accents and case do not count) are the same act, unless both give a folio and the folios differ. The same wedding under two ARKs counts once.
- A clue from another relative's act, with another folio, counts as another act.
- A group with no folio and only index cards is printed as `independencia no comprobada` and does not count.
- With two or more independent, checked acts the hypothesis is `corroborada`; otherwise it stays `hipotesis`. Duplicates never lift a hypothesis to a certainty.

Exit 0 when it printed, 2 on a file it cannot read.
