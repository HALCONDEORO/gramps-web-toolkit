"""gwt-independent on invented clues: the same wedding under two ARKs is one clue."""
import contextlib, io, os, tempfile, unittest
import gwt_independent as I

HEAD = 'hypothesis\tark\tplace\tdate\ttipo\tfolio\tnivel\n'


def run(body, *extra):
    with tempfile.TemporaryDirectory() as d:
        path = os.path.join(d, 'c.tsv')
        with open(path, 'w', encoding='utf-8') as fh:
            fh.write(HEAD + body)
        out = io.StringIO()
        with contextlib.redirect_stdout(out), contextlib.redirect_stderr(io.StringIO()):
            code = I.main(['--clues', path, *extra])
    return code, out.getvalue()


class Independent(unittest.TestCase):
    def test_two_profiles_of_one_wedding_count_once(self):
        _, out = run('H1\t1:1:AAAA-001\tVilla\t1805-05-02\tmatrimonio\t\tindice\n'
                     'H1\t1:1:AAAA-002\tvilla\t1805-05-02\tMatrimonio\t\tindice\n')
        assert 'hipotesis\t2 clues, 1 acts' in out

    def test_another_folio_is_another_act(self):
        _, out = run('H1\ta\tVilla\t1805-05-02\tmatrimonio\t12\tacta\n'
                     'H1\tb\tVilla\t1805-05-02\tmatrimonio\t13\tacta\n')
        assert 'corroborada' in out and '2 acts, 2 checked' in out

    def test_index_only_group_is_not_proven(self):
        _, out = run('H1\ta\tVilla\t1805-05-02\tmatrimonio\t\tindice\n'
                     'H1\tb\tVilla\t1810-01-01\tbautismo\t\tindice\n')
        assert 'hipotesis' in out and out.count('independencia no comprobada') == 2

    def test_index_cards_with_folios_are_not_checked(self):
        _, out = run('H1\ta\tVilla\t1805-05-02\tmatrimonio\t12\tindice\n'
                     'H1\tb\tVilla\t1810-01-01\tbautismo\t14\tindice\n')
        assert 'hipotesis' in out and '0 checked' in out

    def test_the_same_day_in_other_formats_is_one_act(self):
        _, out = run('H1\ta\tVilla\t1805-05-02\tmatrimonio\t\tacta\n'
                     'H1\tb\tVilla\t2 May 1805\tmatrimonio\t\tacta\n'
                     'H1\tc\tVilla\t2 mayo 1805\tmatrimonio\t\tacta\n'
                     'H1\td\tVilla\t02/05/1805\tmatrimonio\t\tacta\n')
        assert 'hipotesis' in out and '4 clues, 1 acts' in out

    def test_place_marks_and_tipo_words_do_not_split_an_act(self):
        _, out = run('H1\ta\tSaint-Arnoult\t1805-05-02\tmatrimonio\t\tacta\n'
                     'H1\tb\tsaint arnoult\t1805-05-02\tBoda\t\tacta\n')
        assert '2 clues, 1 acts' in out

    def test_an_unreadable_date_or_empty_field_is_never_grouped_or_counted(self):
        _, out = run('H1\ta\tVilla\tcirca 1805\tmatrimonio\t\tacta\n'
                     'H1\tb\tVilla\tcirca 1805\tmatrimonio\t\tacta\n'
                     'H1\tc\t\t1805-05-02\tmatrimonio\t\tacta\n')
        assert '3 acts, 0 checked' in out and out.count('revisar a mano') == 3

    def test_a_row_that_bridges_two_groups_joins_them(self):
        _, out = run('H1\ta\tVilla\t1805-05-02\tmatrimonio\t12\tacta\n'
                     'H1\tb\tVilla\t1805-05-02\tmatrimonio\t\tindice\n'
                     'H1\tc\tVilla\t1805-05-02\tmatrimonio\t12\tacta\n')
        assert '3 clues, 1 acts' in out

    def test_two_spellings_of_one_folio_are_one_act_and_do_not_corroborate(self):
        _, out = run('H1\tA\tExampletown\t1805-05-02\tmarriage\tf. 12 recto\tacta\n'
                     + 'H1\tB\tExampletown\t1805-05-02\tmarriage\t12r\tacta\n')
        assert 'hipotesis\t2 clues, 1 acts' in out
        for same in ('fol. 12 r', 'F.12R', '12 recto.', 'folio 012 r'):
            assert I.folio_key(same) == '12r', same

    def test_recto_and_verso_are_two_folios_and_two_acts_corroborate(self):
        assert I.folio_key('12 verso') == I.folio_key('f. 12 v') == '12v' != I.folio_key('12r')
        _, out = run('H1\tA\tExampletown\t1805-05-02\tmarriage\t12r\tacta\n'
                     'H1\tB\tExampletown\t1805-05-02\tmarriage\t12v\tacta\n')
        assert 'corroborada' in out

    def test_a_book_or_act_prefix_is_never_cut_off(self):
        for text in ('libro 2 f. 12 r', 'acta 7', '12r bis', '12 rv', 'f. 12 recto verso'):
            assert I.folio_key(text) == I.fold(text), text
        assert I.folio_key('libro 2 f. 12 r') != I.folio_key('libro 3 f. 12 r') != I.folio_key('12r')

    def test_a_day_that_never_existed_is_not_read(self):
        for text in ('1805-02-31', '31/02/1805', '31 February 1805', '1805-02-29', '1805-04-31', '1805-05-00'):
            assert I.iso_date(text) is None, text
        assert I.iso_date('1804-02-29') == '1804-02-29' and I.iso_date('29/02/1804') == '1804-02-29'
        _, out = run('H2\tC\tExampletown\t1805-02-31\tmarriage\t12r\tacta\n'
                     'H2\tD\tExampletown\t1805-03-02\tmarriage\t13r\tacta\n')
        assert 'hipotesis' in out and 'corroborada' not in out

    def test_two_checked_acts_corroborate_and_one_does_not(self):
        _, out = run('H1\ta\tVilla\t1805-05-02\tmatrimonio\t12\tacta\n'
                     'H1\tb\tVilla\t1810-01-01\tbautismo\t\tacta\n'
                     'H2\tc\tVilla\t1812-01-01\tbautismo\t\tacta\n')
        assert 'H1\tcorroborada' in out and 'H2\thipotesis' in out

    def test_json_and_bad_input(self):
        code, out = run('H1\ta\tVilla\t1805-01-01\tmatrimonio\t\tacta\n', '--json')
        assert code == 0 and '"checked": 1' in out
        with tempfile.TemporaryDirectory() as d:
            path = os.path.join(d, 'c.tsv')
            open(path, 'w').write('hypothesis\tark\n')
            with contextlib.redirect_stderr(io.StringIO()):
                assert I.main(['--clues', path]) == 2


if __name__ == '__main__':
    unittest.main()
