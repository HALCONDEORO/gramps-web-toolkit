"""Lote 24: `gwt-noise classify --json` y `gwt-doubts --json` dicen lo mismo que sus tablas."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import gwt_doubts as D
import gwt_noise as N

RULES = {'families': [{'name': 'Sample', 'noise': ['Samble', 'Sampel'], 'anchors': ['Anchorton', 'Old Mill']}],
         'distinct': [['Foxe', 'Fox'], ['Gale', 'Gail', 'Gayle']]}


def run(main, argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = main(argv)
    return code, out.getvalue(), err.getvalue()


class NoiseJson(unittest.TestCase):
    def setUp(self):
        d = tempfile.mkdtemp()
        self.rules = os.path.join(d, 'r.json')
        with open(self.rules, 'w', encoding='utf-8') as f:
            json.dump(RULES, f)
        self.rows = os.path.join(d, 'hits.tsv')
        with open(self.rows, 'w', encoding='utf-8') as f:
            f.write('surname\tcontext\n')
            f.write('Samble\tgodmother Mary, of Elsewhere\n')
            f.write('Samble\tgodmother Mary, of Anchorton\n')
            f.write('Nobody\tnothing\n')

    def test_classify_json_matches_the_table(self):
        argv = ['classify', '--rules', self.rules, '--in', self.rows]
        code, table, _ = run(N.main, argv)
        self.assertEqual(code, 0)
        code, out, _ = run(N.main, argv + ['--json'])
        self.assertEqual(code, 0)
        lines = table.strip().splitlines()
        want = [dict(zip(['surname', 'verdict', 'why'], line.split('\t'))) for line in lines]
        self.assertEqual(len(want), 3)
        self.assertEqual([r['verdict'] for r in want], ['noise', 'deep-read', 'unknown'])
        self.assertEqual(json.loads(out), want)

    def test_classify_json_for_one_surname(self):
        code, out, _ = run(N.main, ['classify', '--rules', self.rules, '--surname', 'Samble',
                                    '--context', 'of Anchorton', '--json'])
        self.assertEqual(code, 0)
        got = json.loads(out)
        self.assertEqual(len(got), 1)
        self.assertEqual(got[0]['verdict'], 'deep-read')


class DoubtsJson(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.mkdtemp()
        self.rows = os.path.join(self.dir, 'acts.tsv')
        self.outdir = os.path.join(self.dir, 'review')
        with open(self.rows, 'w', encoding='utf-8') as f:
            f.write('vista\tfecha\tlibro\ttexto\textra\n')
            f.write('0042\t12 mars 1793\tLibro A\tbautice a Maria alh_ja zorvalo hija de luis y de ana lopez\tx\n')
            f.write('0042\t\tLibro A\tsepultura de Pedro Garci? anciano vecino del lugar\ty\n')
            f.write('0043\t1 avril 1793\tLibro A\tbautice a Juan zorvalo hijo de luis y de ana lopez\tz\n')

    def test_doubts_json_matches_the_table(self):
        code, table, err = run(D.main, ['--rows', self.rows, '--outdir', self.outdir])
        self.assertEqual(code, 0)
        os.remove(os.path.join(self.outdir, '0042.txt'))
        code, out, err_json = run(D.main, ['--rows', self.rows, '--outdir', self.outdir, '--json'])
        self.assertEqual(code, 0)
        lines = table.strip().splitlines()
        want = [dict(zip(['image', 'acts', 'doubts', 'file'], line.split('\t'))) for line in lines[1:]]
        self.assertEqual(want, [{'image': '0042', 'acts': '2', 'doubts': '2', 'file': '0042.txt'}])
        self.assertEqual(json.loads(out), [{'image': '0042', 'acts': 2, 'doubts': 2, 'file': '0042.txt'}])
        self.assertEqual(err, err_json)  # the count line on stderr does not change
        self.assertTrue(os.path.exists(os.path.join(self.outdir, '0042.txt')))  # the sheet is still written

    def test_doubts_json_is_empty_when_nothing_is_doubtful(self):
        clean = os.path.join(self.dir, 'clean.tsv')
        with open(clean, 'w', encoding='utf-8') as f:
            f.write('vista\tfecha\tlibro\ttexto\textra\n')
            f.write('0044\t1 mai 1793\tLibro A\tbautice a Juan zorvalo hijo de luis y de ana lopez\tz\n')
        code, out, _ = run(D.main, ['--rows', clean, '--outdir', self.outdir, '--json'])
        self.assertEqual(code, 1)
        self.assertEqual(json.loads(out), [])
