"""Lote 20: `sources` and `variantes` answer in JSON the same rows their tables print."""
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gwt_ledger as L


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        try:
            code = L.main(list(argv))
        except SystemExit as exc:  # a usage refusal
            code = exc.code
    return code, out.getvalue(), err.getvalue()


DIARIO = ('person_key\tperson_label\tsource\tquery\tdate\tresult\tevidence\tagent\tnext_date\tcontrol\n'
          'ana-zorvalo\tAna Zorvalo\tbeniel-bautismos-1793-1798\tAna Zorvalo 1795\t1795-06-17\thit\tvista 87\t'
          'lane-a\t\t\n'
          'ana-zorvalo\tAna Zorvalo\tad41-209-2\tZorvalo\t1699-07-17\tnone\tv0164\tlane-b\t\t\n'
          'ana-zorvalo\tAna Zorvalo\tad41-209-2\tAna Zorvalo 1795\t1700-01-18\thit\tv0012\tlane-c\t\t\n')


class JsonReports(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.path = os.path.join(self.dir.name, 'diario.tsv')
        with open(self.path, 'w', encoding='utf-8') as fh:
            fh.write(DIARIO)

    def tearDown(self):
        self.dir.cleanup()

    def test_variantes_json_matches_the_table_row_for_row(self):
        code, table, _ = run('--ledger', self.path, 'variantes', '--name', 'Ana Zorvalo')
        self.assertEqual(code, 0)
        code, out, _ = run('--ledger', self.path, 'variantes', '--name', 'Ana Zorvalo', '--json')
        self.assertEqual(code, 0)
        lines = table.strip().splitlines()
        self.assertEqual(lines[0].split('\t'), ['variant', 'hits', 'searches'])
        self.assertEqual(len(lines), 3)  # two variants, so the comparison below is not empty on both sides
        self.assertEqual(json.loads(out), [
            {'variant': row.split('\t')[0], 'hits': int(row.split('\t')[1]), 'searches': int(row.split('\t')[2])}
            for row in lines[1:]])

    def test_variantes_json_keeps_the_order_the_table_uses(self):
        _code, out, _ = run('--ledger', self.path, 'variantes', '--name', 'Ana Zorvalo', '--json')
        got = json.loads(out)
        self.assertEqual([r['variant'] for r in got], ['Ana Zorvalo 1795', 'Zorvalo'])
        self.assertEqual([(r['hits'], r['searches']) for r in got], [(2, 2), (0, 1)])

    def test_sources_json_matches_the_table(self):
        code, table, _ = run('--ledger', self.path, 'sources')
        self.assertEqual(code, 0)
        code, out, _ = run('--ledger', self.path, 'sources', '--json')
        self.assertEqual(code, 0)
        lines = table.splitlines()  # no strip: the registry's empty trailing columns are real columns
        header = lines[0].split('\t')
        want = [dict(zip(header, row.split('\t'))) for row in lines[1:]]
        self.assertEqual(json.loads(out), want)
        self.assertTrue(want)  # the registry is not empty, so the comparison means something

    def test_sources_json_honours_country(self):
        _code, table, _ = run('--ledger', self.path, 'sources', '--country', 'ES')
        _code, out, _ = run('--ledger', self.path, 'sources', '--country', 'ES', '--json')
        self.assertEqual(len(json.loads(out)), len(table.strip().splitlines()) - 1)
        self.assertTrue(all(r['country'].upper() == 'ES' for r in json.loads(out)))
