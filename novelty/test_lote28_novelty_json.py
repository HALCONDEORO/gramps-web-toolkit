"""Lote 28: `gwt-novelty --persons --json` dice lo mismo que el TSV de personas."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import gwt_novelty as N


def run(argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = N.main(argv)
    return code, out.getvalue(), err.getvalue()


class PersonsJson(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.dump = os.path.join(self.dir, 'dump.json')
        import gzip
        with gzip.open(self.dump, 'wt', encoding='utf-8') as f:
            json.dump({'objects': {'people': [{'handle': 'p1', 'gramps_id': 'I1', 'gender': 1,
                                               'primary_name': {'first_name': 'Otra', 'surname_list': [
                                                   {'surname': 'Persona'}]}}],
                                   'families': [], 'events': [], 'citations': [], 'notes': []}}, f)
        self.persons = os.path.join(self.dir, 'x.persons.tsv')
        with open(self.persons, 'w', encoding='utf-8') as f:
            f.write('name\tyears\tfather\tmother\n')
            f.write('Ana Zorvalo\t1795-1860\tLuis Zorvalo\tAna Lopez\n')
            f.write('Otra Persona\t\t\t\n')

    def test_persons_json_matches_the_tsv(self):
        argv = ['--dump', self.dump, '--persons', self.persons]
        code, table, _ = run(argv)
        self.assertEqual(code, 0)
        code, out, _ = run(argv + ['--json'])
        self.assertEqual(code, 0)
        lines = table.rstrip('\n').splitlines()
        self.assertEqual(lines[0].split('\t'), list(N.PERSON_COLUMNS))
        want = [dict(zip(N.PERSON_COLUMNS, line.split('\t'))) for line in lines[1:]]
        self.assertEqual(len(want), 2)
        self.assertEqual(json.loads(out), want)

    def test_persons_json_keeps_the_note_on_stderr(self):
        _code, _table, err = run(['--dump', self.dump, '--persons', self.persons])
        _code, _out, err_json = run(['--dump', self.dump, '--persons', self.persons, '--json'])
        self.assertEqual(err, err_json)
        self.assertIn('people seen in the dump', err)

    def test_persons_json_with_only_new_keeps_only_the_new_answer(self):
        code, out, _ = run(['--dump', self.dump, '--persons', self.persons, '--only-new', '--json'])
        self.assertEqual(code, 0)
        got = json.loads(out)
        self.assertEqual([r['name'] for r in got], ['Ana Zorvalo'])  # la que no está en el volcado
        self.assertEqual(got[0]['verdict'], 'new')
