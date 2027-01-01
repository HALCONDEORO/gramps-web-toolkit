"""`reparto --json` gives the split as objects, and `seen --json` says `full` where the warning says it."""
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


class RepartoJson(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.ledger = os.path.join(self.dir.name, 'diario.tsv')

    def tearDown(self):
        self.dir.cleanup()

    def test_reparto_json_splits_the_unread_images_between_the_lanes(self):
        code, out, _ = run('--ledger', self.ledger, 'reparto', '--ark', 'ark:/demo/7', '--total', '10',
                           '--readers', 'lane-a,lane-b', '--json')
        self.assertEqual(code, 0)
        rows = json.loads(out)
        self.assertEqual([r['reader'] for r in rows], ['lane-a', 'lane-b'])
        covered = sorted((rng for row in rows for rng in row['ranges']))
        self.assertEqual(covered[0][0], 1)
        self.assertEqual(covered[-1][1], 10)
        self.assertTrue(all(isinstance(pair, list) and len(pair) == 2 for pair in covered))

    def test_reparto_without_json_prints_the_same_split_as_text(self):
        code, out, _ = run('--ledger', self.ledger, 'reparto', '--ark', 'ark:/demo/7', '--total', '10',
                           '--readers', 'lane-a,lane-b')
        self.assertEqual(code, 0)
        self.assertIn('lane-a: 1-5', out)
        self.assertIn('lane-b: 6-10', out)
        self.assertIn('report: gwt-ledger mark', out)

    def test_reparto_json_exits_1_when_nothing_is_left(self):
        run('--ledger', self.ledger, 'mark', '--ark', 'ark:/demo/7', '--image-from', '1', '--image-to', '10',
            '--reader', 'lane-a', '--date', '2026-12-31', '--result', 'negative', '--ref', 'v0001')
        code, out, _ = run('--ledger', self.ledger, 'reparto', '--ark', 'ark:/demo/7', '--total', '10',
                           '--readers', 'lane-a,lane-b', '--json')
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), [{'reader': 'lane-a', 'ranges': []}, {'reader': 'lane-b', 'ranges': []}])


class SeenScope(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.ledger = os.path.join(self.dir.name, 'diario.tsv')
        run('--ledger', self.ledger, 'mark', '--ark', 'ark:/demo/7', '--image-from', '10', '--image-to', '12',
            '--reader', 'lane-a', '--date', '2026-12-31', '--result', 'negative', '--ref', 'v0001')

    def tearDown(self):
        self.dir.cleanup()

    def test_seen_json_says_full_where_the_warning_says_full(self):
        code, out, _ = run('--ledger', self.ledger, 'seen', '--ark', 'ark:/demo/7', '--image', '11',
                           '--reader', 'lane-b', '--date', '2027-01-01', '--days', '7', '--json')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)[0]['scope'], 'full')
        code, _, err = run('--ledger', self.ledger, 'seen', '--ark', 'ark:/demo/7', '--image', '11',
                           '--reader', 'lane-b', '--date', '2027-01-01', '--days', '7')
        self.assertIn('(negative, full, v0001)', err)

    def test_seen_json_keeps_a_scope_the_reading_carries(self):
        run('--ledger', self.ledger, 'mark', '--ark', 'ark:/demo/7', '--image-from', '13', '--image-to', '13',
            '--reader', 'lane-c', '--date', '2026-12-31', '--result', 'found', '--ref', 'v0002', '--scope', 'crop')
        code, out, _ = run('--ledger', self.ledger, 'seen', '--ark', 'ark:/demo/7', '--image', '13',
                           '--reader', 'lane-b', '--date', '2027-01-01', '--days', '7', '--json')
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(out)[0]['scope'], 'crop')
