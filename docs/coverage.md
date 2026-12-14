# gwt-coverage

A shared log of which book images have been read, so parallel agents do not open the same pages twice. One TSV row per book and image range, written before the agent moves on.

Standard library only. `gwt-coverage seen --file LOG --book TEXT [--ark ID] [--images 60-80]` is read before opening a book and lists every row for that book whose image range overlaps; it exits `1` when none does. `gwt-coverage add --file LOG --branch B --book TEXT --ark ID --images 69 --years 1794 --place P --result finding --agent NAME` appends a row. `gwt-coverage convert` with a missing `--from-file` prints one line on stderr and exits `2`.

The columns are `rama`, `libro`, `ark_o_item`, `vue_imagen`, `años`, `comuna`, `hallazgo_o_vacio`, `fecha`, `agente`. `--result` takes `finding`, `empty`, `blocked` or `partial` (or the log's own `hallazgo`, `vacio`, `bloqueado`, `parcial`). Writers hold a file lock, an exact repeat is not written twice, and tabs and line breaks inside a field are replaced by spaces. `gwt-coverage convert --from-file OLD --to-file NEW` moves a log from the first column order (date and agent first, with a note column) to this one.

When assigning a shared batch, use `seen --file LOG --ark DEMO-UNIT-1 --images 12-20 --readings-only` to list only overlapping rows recorded as `finding` or `empty` for that exact ARK or item identifier. Use an identifier that names the same book or unit in both runs. Blocked or partial rows and those with an unknown, inverted or nonpositive range do not qualify. The option requires `--ark` and a positive range in ascending order (a single image is valid); an invalid query exits `2`. Exit `0` means at least one recorded overlap, not that every requested image has been read. Exit `1` means no qualifying overlap in the log. The default `seen` still lists contextual rows.

To check independent double reading of full pages, use [gwt-ledger](ledger.md) `query --ark ID` and read the `double_read` field. `scan check` reports search gaps, not independent readers.
