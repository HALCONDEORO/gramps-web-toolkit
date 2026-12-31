"""gwt-fan says why a cell came out with no name, instead of leaving the owner to guess.

A person with no events at all is treated as possibly living, and a possibly living person is shown as an
id, not a name (or with no label at all in the outer rings). With a dump of people who have no events the
whole chart comes out nameless, which is what a reader met: the warning says so and names --private.
Invented names throughout.
"""
import contextlib
import io
import json
import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gwt_fan as F


def dump(with_events):
    people, events, fams = [], [], []
    top = 2 ** 3
    for n in range(1, top):
        refs = []
        if with_events:
            events += [{'handle': f'b{n}', 'type': 'Birth', 'date': {'dateval': [0, 0, 1850, False]}},
                       {'handle': f'd{n}', 'type': 'Death', 'date': {'dateval': [0, 0, 1920, False]}}]
            refs = [{'ref': f'b{n}'}, {'ref': f'd{n}'}]
        people.append({'handle': f'p{n}', 'gramps_id': f'I{n}',
                       'primary_name': {'first_name': 'Ana', 'surname_list': [{'surname': 'Ruiz'}]},
                       'parent_family_list': [f'f{n}'] if 2 * n < top else [], 'family_list': [],
                       'event_ref_list': refs})
        if 2 * n < top:
            fams.append({'handle': f'f{n}', 'father_handle': f'p{2 * n}', 'mother_handle': f'p{2 * n + 1}',
                         'child_ref_list': []})
    return {'dumped_at': '2024-01-05T08:00:00+0000', 'objects': {'people': people, 'events': events,
                                                                'families': fams, 'places': []}}


def run(with_events, *extra):
    folder = tempfile.mkdtemp()
    path = os.path.join(folder, 't.json')
    with open(path, 'w', encoding='utf-8') as fh:
        json.dump(dump(with_events), fh)
    err = io.StringIO()
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(err):
        code = F.main(['--dump', path, '--root', 'I1', '--out', os.path.join(folder, 'f.svg'),
                       '--generations', '3', *extra])
    return code, err.getvalue()


class UnnamedWarning(unittest.TestCase):
    def test_a_chart_that_loses_every_name_says_why(self):
        code, err = run(False)
        self.assertEqual(code, 0)
        self.assertIn('ninguna de las', err)
        self.assertIn('--private', err)

    def test_a_private_export_is_not_warned_about(self):
        _code, err = run(False, '--private')
        self.assertNotIn('ninguna de las', err)

    def test_a_chart_whose_people_have_events_says_nothing(self):
        _code, err = run(True)
        self.assertNotIn('ninguna de las', err)
