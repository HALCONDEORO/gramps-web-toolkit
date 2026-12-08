"""gwt-negative on invented searches."""
import contextlib, io, os, tempfile, unittest
import gwt_negative as N

HEAD = 'registro\trango\tmetodo\tvariantes\tactos_leidos\tsin_error\tfecha\tno_cubierto\tresultado\n'
FULL = ['Book A', 'ims 1-90', 'OCR regex', 'Serpa; Sierpe', 'si', '90', '2026-12-08', '', 'not found']


def run(*rows, extra=()):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'n.tsv')
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(HEAD + ''.join('\t'.join(r) + '\n' for r in rows))
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = N.main(['--negatives', path, *extra])
    return code, out.getvalue()


def row(**kw):
    r = dict(zip(N.COLUMNS, FULL))
    r.update(kw)
    return [r[c] for c in N.COLUMNS]


class Negative(unittest.TestCase):
    def test_a_complete_search_is_firme(self):
        assert run(row())[1] == 'Book A\tfirme\n'

    def test_margin_only_is_never_firme(self):
        out = run(row(actos_leidos='no'))[1]
        assert 'PARCIAL' in out and 'the acts were not read' in out

    def test_each_missing_fact_makes_it_partial(self):
        for col, text in N.NEEDED:
            out = run(row(**{col: ''}))[1]
            assert 'PARCIAL' in out and text in out, col

    def test_something_not_covered_makes_it_partial(self):
        out = run(row(no_cubierto='ims 91-120'))[1]
        assert 'PARCIAL' in out and 'not covered: ims 91-120' in out

    def test_json_and_bad_input(self):
        code, out = run(row(), extra=('--json',))
        assert code == 0 and '"verdict": "firme"' in out
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'n.tsv')
            open(path, 'w').write('registro\n')
            with contextlib.redirect_stderr(io.StringIO()):
                assert N.main(['--negatives', path]) == 2


if __name__ == '__main__':
    unittest.main()
