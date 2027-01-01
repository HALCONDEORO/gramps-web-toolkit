"""Lote 22: `read-check --json` says what the five columns say, without the spreadsheet guard the TSV needs."""
import io
import json
import os
import sys
import tempfile
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

sys.path.insert(0, os.path.dirname(__file__))
import gwt_report as R

DUMP = Path(os.path.dirname(__file__), 'fixtures', 'read-check-dump.json')


def rows(text):
    handle = tempfile.NamedTemporaryFile('w', suffix='.tsv', delete=False, encoding='utf-8')
    handle.write(text)
    handle.close()
    return handle.name


def answers(text, *extra):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        assert R.main(['read-check', str(DUMP), '--rows', rows(text)] + list(extra)) == 0
    return out.getvalue(), err.getvalue()


LIST = ('person\ttype\tplace\n'
        'DEMO-I1\tbirth\tAlmarzo\n'
        'DEMO-I2\tbirth\tAlmarzo\n'
        'DEMO-I9\tbirth\t\n')


def test_json_has_the_same_cells_as_the_table():
    table, _ = answers(LIST)
    out, _ = answers(LIST, '--json')
    lines = table.strip().splitlines()
    assert lines[0].split('\t') == ['person', 'type', 'place', 'status', 'why']
    want = [dict(zip(['person', 'type', 'place', 'status', 'why'], line.split('\t'))) for line in lines[1:]]
    assert want and [r['status'] for r in want] == ['leida', 'posible', 'sin-persona']
    assert json.loads(out) == want


def test_json_keeps_the_tally_line_on_stderr():
    _table, err = answers(LIST)
    _out, err_json = answers(LIST, '--json')
    assert err == err_json
    assert err.startswith('gwt-report read-check: ')
    assert 'leida 1' in err and 'posible 1' in err


def test_json_does_not_quote_a_cell_that_the_tsv_has_to_guard():
    text = 'person\ttype\tplace\n' + 'DEMO-I1\tbirth\t=Almarzo\n'
    table, _ = answers(text)
    out, _ = answers(text, '--json')
    assert "'=Almarzo" in table  # the TSV keeps the spreadsheet guard
    assert json.loads(out)[0]['place'] == '=Almarzo'  # the JSON carries the value itself
