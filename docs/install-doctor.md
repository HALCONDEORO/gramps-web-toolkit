---
title: "Check that every gwt command resolves: install doctor"
description: "Check offline that each gramps-web-toolkit command points to a real module and function, and that the packaging settings agree with each other."
---

# Install doctor

`doctor/gwt_install_doctor.py` is an offline, read-only diagnostic of how this
toolkit is packaged. It answers: will each `[project.scripts]` console script
resolve to a real module and function, and is the packaging config consistent?

```
python3 doctor/gwt_install_doctor.py [--root DIR] [--json] [--strict]
```

Exit codes: `0` ok, `1` errors (or warnings with `--strict`), `2` no usable `pyproject.toml`.

## What it does

- Parses `pyproject.toml` with `tomllib` when available (stdlib on Python 3.11+).
  The project supports Python 3.10, which has no `tomllib`; there the doctor
  does not guess, does not install anything, and does not use a partial TOML
  parser. It reports `fatal_code: "toml-parser-unavailable"`, `status:
  "unknown"`, a message saying the result is UNKNOWN (not a packaging fault),
  and exits `2`. Re-run under Python 3.11+ for a real diagnosis.
- For each console script, resolves the module through the wheel `packages`,
  `force-include` map, and `dev-mode-dirs`, then parses the file with `ast`
  and checks that the target function is defined. Nothing is imported or run.
- Checks that wheel packages have `__init__.py`, force-include sources exist,
  dev-mode dirs exist, and the readme / license files exist.
- Warns when a script is reachable only through editable-install dirs (`dev-only`).
- Looks up optional tools and the console scripts on `PATH` with `shutil.which`.
- Reads the shebang of the installed scripts and says when they point at a Python
  that no longer exists (see `interpreter` below).
- Compares the modes on disk with the ones the index records. The set of
  executable files comes from `.git/index` itself (versions 2, 3 and 4, read as
  bytes: no `git`, no subprocess), so the count is the one git would use. When
  files the index marks `100755` carry no exec bit on disk, a filesystem is
  dropping it, git calls them modified, and `git pull --ff-only` refuses even on
  a fresh clone. It names the files and the one command that fixes it,
  `git config core.fileMode false`. Any number of lost bits is reported, one or
  all of them. A checkout that already sets `core.fileMode = false` gets no
  warning. A worktree is followed through the `gitdir:` pointer in its `.git`
  file: the index is read from that git directory and `core.fileMode` from the
  main repository's config, reached by `commondir`.
- Rejects any configured path that is absolute or escapes the root.

## What it deliberately does not do

No network, subprocess, shell, installs, credential reads, or writes. Because
it never imports anything, it cannot know whether an optional extra (such as
`mh` → `playwright`) is installed. Those are reported as `installed: "unknown"`,
along with which scripts statically import the extra's packages.
PATH results are informational only.

## Output

Human summary by default; `--json` emits the full report: `scripts`
(status and issues per script), `packaging`, `extras`, `tools`, `interpreter`,
`checkout`, `summary`, `ok`.
Issue levels are `error` or `warning`. Codes: `bad-entry`, `module-unreachable`,
`module-unparsable`, `function-missing`, `dev-only`, `package-missing`,
`force-include-missing`, `dev-dir-missing`, `project-file-missing`,
`undeclared-optional`, `bad-interpreter`, `exec-bit-stripped`.

The last line of the human summary counts what the doctor could not check: it
reads `result: OK` only when nothing is unknown, `result: OK with N unverifiable`
when unknowns or unprobed extras remain (the line above may say "This is not a
pass"), and `result: PROBLEMS FOUND` on errors. `--strict` still fails on
warnings only, so an unknown never fails a run by itself.

An index that is there but cannot be read (another version, larger than 64 MB,
truncated, unparsable) is reported as `unknown` with the code `index-unreadable`
and the reason, so the run says the bit was NOT checked instead of looking clean;
an unknown does not fail `--strict`, it only stops the report from reading as OK.

The `checkout` block carries `executables` (how many paths the index records as
executable), `checked` (how many of those are on disk and were compared),
`stripped` (the ones without the exec bit, repository-relative), `filemode` (the
value read from the config, when it could be read) and its own `issues`.

## Limits

Static analysis only: functions created dynamically (e.g. via `globals()`) or
star imports are not seen, and `force-include` is matched on `dest == module.py`.

## Tests

`python3 -m unittest doctor/test_install_doctor.py` uses synthetic temp directories only.
`doctor/test_checkout_modes.py` does the same for the mode check, writing
synthetic indexes: an intact file, a stripped one, a partial loss, a file the
index does not mark executable, `core.fileMode = false`, a tree with no `.git`,
a tree with no index, two entries whose padding must be skipped, an index
version 3 with extended flags, an index version 4 with compressed paths, an index
of another version, a truncated one and one larger than the limit (each an
unknown, never a pass), and the two worktree pointers.

On Python 3.10 (no `tomllib`) the TOML-dependent `DoctorTests` class is skipped
(`skipUnless`), because full diagnosis is not supported there: the doctor only
emits the UNKNOWN / `toml-parser-unavailable` diagnostic. This is a test
portability fix, not a functionality change; no parser dependency or fake
parser is added. `NoParserTests` (UNKNOWN diagnostic, path-escape, missing
`pyproject.toml`, fatal exit code, requirement-name parsing) always run on all
versions. On 3.11+ every test runs.
