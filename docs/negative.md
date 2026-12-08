# gwt-negative

"Not found" is a result only as firm as the search behind it. `gwt-negative` reads a TSV with one row per search that found nothing and says whether the negative is `firme` or `PARCIAL`, and what is missing. Offline and read-only; it touches no tree and no site.

Standard library only. Run it as `gwt-negative` once installed, or `python3 kinship/gwt_negative.py`.

```sh
gwt-negative --negatives negatives.tsv [--json]
```

## What it takes

A TSV with a header and the columns `registro`, `rango` (images or pages searched), `metodo` (for example OCR with a regex on name and surname, or reading the acts), `variantes` (the surname variants searched), `actos_leidos` (`si` or `no`), `sin_error` (how many images or pages were read without error), `fecha` (when the search was made), `no_cubierto` (what the search did not cover; empty means nothing) and `resultado`.

## How it judges

A negative is `firme` only when all of these hold:

- the acts were read (`actos_leidos` is `si`);
- the method is not OCR alone: a method that names OCR must also name a reading (`reading`, `lectura`, `manual`, `visual`), and `sin lectura`, `not read` or `no leido` cancel it;
- `rango` names images or pages as numbers (`ims 1-90`, a single image such as `im 57` is one, and several spans such as `1-50; 60-99` are added up; spans that overlap are merged first, so `1-90; 50-100` is 100 images), and `sin_error` is a number above 0 equal to how many images the range names; otherwise the row says `N of M images read without error` or `range cannot be verified`;
- `metodo`, `variantes` and `rango` are real values: `-`, `n/a`, `0`, `no`, `ninguno`, `none` and `?` count as empty;
- `fecha` is a real date, `YYYY-MM-DD`;
- `resultado` is a not-found value (`not found`, `no aparece`, `no consta`, `no encontrado`, `sin hallazgo`, `nothing found`); a result that says something was found is never firme;
- `no_cubierto` is empty or a placeholder such as `ninguno`.

Otherwise the row is `PARCIAL`, followed by one line for each thing that is missing. A partial negative is a lead to go on, not a closed book. Exit 0 when it printed, 2 on a file it cannot read.
