"""gwt-warn death checks on invented trees. Every name and year here is invented."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gwt_warn_death as D
from test_gwt_collapse import dump, man, woman
from test_gwt_warn import run, codes


def with_deaths(data, years):
    """The dump with a death event of the given year on each person named."""
    objects = data['objects']
    for person in objects['people']:
        year = years.get(person['gramps_id'])
        if year:
            person['death_ref_index'] = len(person['event_ref_list'])
            person['event_ref_list'].append({'ref': 'd' + person['gramps_id']})
            objects['events'].append({'handle': 'd' + person['gramps_id'], 'date': {'dateval': [1, 1, year, False]}})
    return data


def family(deaths, born=(1800, 1805, 1830)):
    father, mother, child = born
    return with_deaths(dump([man('F', father), woman('M', mother), man('K', child)], [('F', 'M', ['K'])]), deaths)


class OwnLifeTest(unittest.TestCase):
    def test_a_normal_life_is_quiet(self):
        self.assertEqual(codes(run(family({'F': 1870, 'M': 1880, 'K': 1900}))[1]), [])

    def test_death_before_birth_is_an_error(self):
        code, rows, _ = run(family({'K': 1829}))
        self.assertEqual((code, codes(rows)), (1, [('death-before-birth', 'K')]))
        self.assertIn('born 1830, died 1829', rows[0][4])

    def test_death_in_the_birth_year_is_fine(self):
        self.assertEqual(codes(run(family({'K': 1830}))[1]), [])

    def test_a_life_over_the_limit_is_a_warning(self):
        rows = run(family({'F': 1906}))[1]
        self.assertEqual(codes(rows), [('life-too-long', 'F')])

    def test_the_limit_is_inclusive_and_set_by_an_option(self):
        self.assertEqual(codes(run(family({'F': 1905}))[1]), [])
        self.assertEqual(codes(run(family({'F': 1905}), '--max-age', '104')[1]), [('life-too-long', 'F')])

    def test_a_person_without_a_birth_year_is_not_judged(self):
        data = with_deaths(dump([man('F')], []), {'F': 1700})
        self.assertEqual(codes(run(data)[1]), [])


class ParentDeathTest(unittest.TestCase):
    def test_a_birth_after_the_mothers_death_is_an_error(self):
        code, rows, _ = run(family({'M': 1829}))
        self.assertEqual((code, codes(rows)), (1, [('born-after-parent-death', 'K')]))
        self.assertIn('mother M died 1829', rows[0][4])

    def test_a_birth_in_the_year_of_the_mothers_death_is_fine(self):
        self.assertEqual(codes(run(family({'M': 1830}))[1]), [])

    def test_a_posthumous_birth_the_next_year_is_fine(self):
        self.assertEqual(codes(run(family({'F': 1829}))[1]), [])

    def test_a_birth_two_years_after_the_fathers_death_is_an_error(self):
        rows = run(family({'F': 1828}))[1]
        self.assertEqual(codes(rows), [('born-after-parent-death', 'K')])
        self.assertIn('father F died 1828', rows[0][4])

    def test_a_death_index_outside_the_events_is_ignored(self):
        data = family({})
        data['objects']['people'][0]['death_ref_index'] = 7
        self.assertEqual(D.death_years(data['objects']), {})


class YearsTest(unittest.TestCase):
    def test_death_years_reads_only_death_events(self):
        data = family({'F': 1870})
        self.assertEqual(D.death_years(data['objects']), {'F': 1870})

    def test_a_dateval_without_a_year_is_skipped(self):
        data = family({'F': 1870})
        data['objects']['events'][-1]['date']['dateval'] = [1, 1, 0, False]
        self.assertEqual(D.death_years(data['objects']), {})


if __name__ == '__main__':
    unittest.main()
