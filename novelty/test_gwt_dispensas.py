import io, os, tempfile, unittest
from contextlib import redirect_stderr, redirect_stdout
import gwt_dispensas as d

HEADER = 'novio\tnovia\tfecha\tlibro\timagen\tnotas\n'
ROWS = [
    ('Luis Roda', 'Ana Gil', '1801', 'M1', '10', 'Con dispensa de consanguinidad en tercer grado'),
    ('Hugo Mir', 'Eva Soler', '1802', 'M1', '11', 'sin novedad'),
    ('Dani Pons', 'Ines Bas', '1803', 'M1', '12', 'dispensa de segundo con tercero'),
    ('Teo Gil', 'Lola Ruiz', '1804', 'M1', '13', 'parentesco espiritual'),
    ('Pau Mas', 'Eli Gar', '1805', 'M1', '14', 'casaron en 1795 con dispensa, 2 hijos'),
    ('Mar Sol', 'Noe Pin', '1806', 'M1', '15', 'afinidad de 2o con 3.o grado'),
    ('Oto Val', 'Isa Cid', '1807', 'M1', '16', 'impedimento de afinidad en 4\u00ba grado'),
]


def write(rows, header=HEADER):
    p = os.path.join(tempfile.mkdtemp(), 'a.tsv')
    with open(p, 'w', encoding='utf-8') as f:
        f.write(header + ''.join('\t'.join(r) + '\n' for r in rows))
    return p


def scan(rows, header=HEADER):
    fields, data = d.read_rows(write(rows, header))
    return d.scan(fields, data)


def by_line(items):
    return {i['line']: i for i in items}


def run(*argv):
    out, err = io.StringIO(), io.StringIO()
    with redirect_stdout(out), redirect_stderr(err):
        code = d.main(list(argv))
    return code, out.getvalue()


class Dispensas(unittest.TestCase):
    def test_rows_without_a_kinship_word_are_left_out(self):
        self.assertNotIn(3, by_line(scan(ROWS)))

    def test_consanguinity_with_a_dispensation_in_third_degree(self):
        item = by_line(scan(ROWS))[2]
        self.assertEqual((item['kinds'], item['degrees']), (['consanguinity', 'dispensation'], [(3, None)]))

    def test_a_pair_of_degrees_is_read_as_a_pair(self):
        self.assertEqual(by_line(scan(ROWS))[4]['degrees'], [(2, 3)])

    def test_spiritual_kinship_is_affinity_not_consanguinity(self):
        self.assertEqual(by_line(scan(ROWS))[5]['kinds'], ['affinity'])

    def test_years_and_counts_are_not_degrees(self):
        item = by_line(scan(ROWS))[6]
        self.assertEqual((item['kinds'], item['degrees']), (['dispensation'], []))

    def test_digit_degrees_with_o_and_ordinal_sign(self):
        got = by_line(scan(ROWS))
        self.assertEqual(got[7]['degrees'], [(2, 3)])
        self.assertEqual(got[8]['degrees'], [(4, None)])
        self.assertEqual(got[8]['kinds'], ['affinity', 'impediment'])

    def test_an_empty_cell_does_not_identify_the_act(self):
        item = scan([('', 'Ana', '1801', 'M1', '1', 'dispensa en tercer grado')])[0]
        self.assertNotIn('groom', item)
        self.assertEqual(item['bride'], 'Ana')

    def test_the_act_is_identified_by_the_known_columns(self):
        item = by_line(scan(ROWS))[2]
        self.assertEqual((item['groom'], item['bride'], item['date'], item['book'], item['image']),
                         ('Luis Roda', 'Ana Gil', '1801', 'M1', '10'))

    def test_any_column_can_hold_the_text(self):
        header = 'groom\tother words\n'
        got = scan([('A', 'dispensa en cuarto grado')], header)
        self.assertEqual(got[0]['degrees'], [(4, None)])

    def test_accents_and_case_are_ignored(self):
        got = scan([('A', 'B', '1', 'M', '1', 'DISPENSA DE CONSANGUINIDAD EN TERCER GRADO')])
        self.assertEqual(got[0]['kinds'], ['consanguinity', 'dispensation'])

    def test_snippet_is_trimmed_around_the_word(self):
        long = 'x ' * 60 + 'dispensa en tercer grado ' + 'y ' * 60
        snip = scan([('A', 'B', '1', 'M', '1', long)])[0]['snippet']
        self.assertIn('dispensa', snip)
        self.assertLessEqual(len(snip), 80)

    def test_output_and_exit_codes(self):
        code, out = run('--rows', write(ROWS))
        self.assertEqual(code, 1)
        self.assertIn('2\tLuis Roda x Ana Gil\t1801\tM1 10\tconsanguinity,dispensation\t3\t', out)
        self.assertIn('\t2-3\t', out)
        self.assertEqual(run('--rows', write([ROWS[1]]))[0], 0)
        self.assertEqual(run('--rows', '/nonexistent/x.tsv')[0], 2)
        self.assertIn('"degrees": [', run('--rows', write(ROWS), '--json')[1])


if __name__ == '__main__':
    unittest.main()
