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

- the acts were read (`actos_leidos` is `si`): a search of the margins or of OCR text alone is never firme;
- `rango`, `metodo`, `variantes`, `sin_error` and `fecha` are all filled in;
- `no_cubierto` is empty.

Otherwise the row is `PARCIAL`, followed by one line for each thing that is missing. A partial negative is a lead to go on, not a closed book. Exit 0 when it printed, 2 on a file it cannot read.
