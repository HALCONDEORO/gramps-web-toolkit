"""`import-tsv --dry-run` checks the whole file and writes nothing; `seen --json` gives the readings as objects."""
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
        except SystemExit as exc:
            code = exc.code
    return code, out.getvalue(), err.getvalue()


FILE = ('who\twhere\twhat\toutcome\twhen\n'
        'Ana Zorvalo\tFamilySearch\tAna Zorvalo bautismo\thit\t1900-01-02\n'
        'Pedro Zorvalo\tFamilySearch\tPedro Zorvalo bautismo\tnone\t1901-02-03\n')


class ImportDryRun(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.ledger = os.path.join(self.dir.name, 'diario.tsv')
        self.file = os.path.join(self.dir.name, 'otro.tsv')
        with open(self.file, 'w', encoding='utf-8') as fh:
            fh.write(FILE)

    def tearDown(self):
        self.dir.cleanup()

    def test_import_dry_run_counts_the_rows_and_writes_nothing(self):
        code, out, _ = run('--ledger', self.ledger, 'import-tsv', self.file,
                           '--map', 'person_key=who,source=where,query=what,result=outcome,date=when', '--dry-run')
        self.assertEqual(code, 0)
        self.assertIn('would import\t2', out)
        self.assertIn('unproven\t1', out)  # the none with no control
        self.assertIn('nothing written', out)
        self.assertFalse(os.path.exists(self.ledger))
        code, out, _ = run('--ledger', self.ledger, 'import-tsv', self.file,
                           '--map', 'person_key=who,source=where,query=what,result=outcome,date=when')
        self.assertEqual(code, 0)
        self.assertIn('imported\t2', out)
        self.assertTrue(os.path.exists(self.ledger))

    def test_import_dry_run_still_refuses_a_file_with_a_bad_row(self):
        bad = os.path.join(self.dir.name, 'malo.tsv')
        with open(bad, 'w', encoding='utf-8') as fh:
            fh.write(FILE + 'Otra Persona\tFamilySearch\talgo\tinventado\t1902-03-04\n')
        code, out, err = run('--ledger', self.ledger, 'import-tsv', bad,
                             '--map', 'person_key=who,source=where,query=what,result=outcome,date=when', '--dry-run')
        self.assertNotEqual(code, 0)
        self.assertIn('nothing imported', err)
        self.assertFalse(os.path.exists(self.ledger))


class SeenJson(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.ledger = os.path.join(self.dir.name, 'diario.tsv')
        run('--ledger', self.ledger, 'mark', '--ark', 'ark:/demo/7', '--image-from', '10', '--image-to', '12',
            '--reader', 'lane-a', '--date', '2026-12-31', '--result', 'negative', '--ref', 'v0001')

    def tearDown(self):
        self.dir.cleanup()

    def test_seen_json_lists_the_other_lanes_reading(self):
        code, out, err = run('--ledger', self.ledger, 'seen', '--ark', 'ark:/demo/7', '--image', '11',
                             '--reader', 'lane-b', '--date', '2027-01-01', '--days', '7', '--json')
        self.assertEqual(code, 0)
        rows = json.loads(out)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]['reader'], 'lane-a')
        self.assertEqual((rows[0]['image_from'], rows[0]['image_to']), ('10', '12'))
        self.assertEqual(rows[0]['ref'], 'v0001')
        self.assertNotIn('warning', err)  # the warnings are for the plain command

    def test_seen_without_json_still_warns_and_exits_the_same(self):
        code, out, err = run('--ledger', self.ledger, 'seen', '--ark', 'ark:/demo/7', '--image', '11',
                             '--reader', 'lane-b', '--date', '2027-01-01', '--days', '7')
        self.assertEqual(code, 0)
        self.assertIn('lane-a read images 10-12', err)

    def test_seen_json_exits_1_when_nothing_was_read(self):
        code, out, _ = run('--ledger', self.ledger, 'seen', '--ark', 'ark:/otro/9', '--image', '3',
                           '--reader', 'lane-b', '--date', '2027-01-01', '--json')
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), [])
