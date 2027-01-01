"""gwt-fulltext cobertura: how far a negative reaches. Invented words and references."""
import io
import json
import os
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout

import gwt_fulltext as T


class Cobertura(unittest.TestCase):
    def test_missing_images_and_noise_words(self):
        with tempfile.TemporaryDirectory() as d:
            answer, arkmap = os.path.join(d, 'r.json'), os.path.join(d, 'm.tsv')
            entries = [{'id': f'ark:/1/DEMO-{n}', 'content': {'textDocument': f'cura Zorvalo parroco palabra{"abc"[n]}'}}
                       for n in range(3)]
            json.dump({'entries': entries}, open(answer, 'w'))
            with open(arkmap, 'w') as fh:
                fh.write('image\treference\n' + ''.join(f'{n + 1}\tark:/1/DEMO-{n}\n' for n in range(5)))
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                self.assertEqual(T.main(['cobertura', answer, '--arkmap', arkmap]), 0)
                self.assertEqual(T.main(['cobertura', answer]), 2)
                self.assertEqual(T.main(['cobertura', answer, '--total', '2']), 2)
            self.assertIn('3 of 5 images', out.getvalue())
            self.assertIn('not in the answer: 2 images', out.getvalue())
            self.assertIn('ruido: cura, parroco, zorvalo', out.getvalue())

    def _answer(self, d, n=3):
        answer, arkmap = os.path.join(d, 'r.json'), os.path.join(d, 'm.tsv')
        entries = [{'id': f'ark:/1/DEMO-{i}', 'content': {'textDocument': f'cura Zorvalo parroco palabra{"abc"[i]}'}}
                   for i in range(n)]
        json.dump({'entries': entries}, open(answer, 'w'))
        with open(arkmap, 'w') as fh:
            fh.write('image\treference\n' + ''.join(f'{i + 1}\tark:/1/DEMO-{i}\n' for i in range(5)))
        return answer, arkmap

    def test_json_gives_the_same_counts_as_the_lines(self):
        with tempfile.TemporaryDirectory() as d:
            answer, arkmap = self._answer(d)
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                self.assertEqual(T.main(['cobertura', answer, '--arkmap', arkmap, '--json']), 0)
            self.assertEqual(json.loads(out.getvalue()),
                             {'source': 'arkmap', 'in_answer': 3, 'total': 5, 'outside': 0,
                              'absent': [4, 5], 'noisy': ['cura', 'parroco', 'zorvalo']})

    def test_json_with_total_names_no_outside_and_no_absent(self):
        with tempfile.TemporaryDirectory() as d:
            answer, _ = self._answer(d, n=2)
            out = io.StringIO()
            with redirect_stdout(out), redirect_stderr(io.StringIO()):
                self.assertEqual(T.main(['cobertura', answer, '--total', '4', '--json']), 0)
            rows = json.loads(out.getvalue())
            self.assertEqual((rows['source'], rows['in_answer'], rows['total']), ('total', 2, 4))
            self.assertIsNone(rows['outside'])
            self.assertIsNone(rows['absent'])     # with --total the group's images are not known


if __name__ == '__main__':
    unittest.main()
