"""Lote 28: `gwt-fulltext filtra --json` dice lo mismo que sus columnas."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import gwt_fulltext as F


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = F.main(argv)
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


def answer(path):
    entries = [
        {'id': 'https://ark.example/3:1:AAA-1', 'content': {'recordDate': '1793', 'recordType': 'Bautismo',
                                                            'recordPlace': 'Almarzo', 'textDocument': 'bautice a Ana'}},
        {'id': 'https://ark.example/3:1:AAA-2', 'content': {'recordDate': '1801', 'recordType': 'Entierro',
                                                            'recordPlace': 'Beniel', 'textDocument': 'sepultura de Pedro'}},
    ]
    with open(path, 'w', encoding='utf-8') as f:
        json.dump({'entries': entries}, f)


class FiltraJson(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.path = os.path.join(self.dir, 'answer.json')
        answer(self.path)

    def test_json_matches_the_table(self):
        argv = ['filtra', self.path, '--lugar', 'Almarzo']
        code, table, err = run(argv)
        self.assertEqual(code, 0)
        code, out, err_json = run(argv + ['--json'])
        self.assertEqual(code, 0)
        lines = table.strip().splitlines()
        want = [dict(zip(['id', 'date', 'type', 'place'], line.split('\t'))) for line in lines]
        self.assertEqual(len(want), 1)
        self.assertEqual(json.loads(out), want)
        self.assertEqual(err, err_json)  # the count line does not change

    def test_json_with_detalle_carries_the_transcript(self):
        _code, table, _ = run(['filtra', self.path, '--detalle'])
        _code, out, _ = run(['filtra', self.path, '--detalle', '--json'])
        got = json.loads(out)
        self.assertEqual([r['text'] for r in got], ['bautice a Ana', 'sepultura de Pedro'])
        self.assertEqual(len(table.strip().splitlines()), 2)

    def test_json_without_detalle_has_no_text_key(self):
        _code, out, _ = run(['filtra', self.path, '--json'])
        self.assertNotIn('text', json.loads(out)[0])

    def test_json_when_nothing_matches_is_empty_and_exits_1(self):
        code, out, _ = run(['filtra', self.path, '--lugar', 'Nadie', '--json'])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), [])
