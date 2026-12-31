"""gwt-fan: a wide cell keeps the name, even when the label has to run along the arc to do it.

The inner rings of a deep fan are wide and shallow: a label laid out radially runs across the ring's
width, which is the short side there, so `fit` shrinks the type until it fits and gets there by dropping
lines, which left the cell with its sosa id and no name. The label is turned a quarter turn and laid along
the arc instead. Invented names throughout.
"""
import contextlib
import io
import json
import os
import re
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gwt_fan as F

LONG = ["Marianela Cuarvandelmo Ostrelbrenta", "Baldomero Quintanar Delmoroja", "Casilda Eufrasia Brentanova",
        "Segismundo Ostrelbrenta Lumara", "Petronila Cuarvandelmo Harlo", "Anacleto Delmoroja Tenvik"]


def tree(depth=2):
    """An invented binary tree of `depth` generations above the root, with long names."""
    people, events, fams = [], [], []
    top = 2 ** (depth + 1)
    for n in range(1, top):
        year = 1900 - 30 * (n.bit_length() - 1)
        events += [{'handle': f'b{n}', 'type': 'Birth', 'date': {'dateval': [0, 0, year, False]}},
                   {'handle': f'd{n}', 'type': 'Death', 'date': {'dateval': [0, 0, year + 70, False]}}]
        words = LONG[n % len(LONG)].split()
        people.append({'handle': f'p{n}', 'gramps_id': f'I{n}',
                       'primary_name': {'first_name': ' '.join(words[:2]),
                                        'surname_list': [{'surname': ' '.join(words[2:])}]},
                       'parent_family_list': [f'f{n}'] if 2 * n < top else [], 'family_list': [],
                       'event_ref_list': [{'ref': f'b{n}'}, {'ref': f'd{n}'}]})
        if 2 * n < top:
            fams.append({'handle': f'f{n}', 'father_handle': f'p{2 * n}', 'mother_handle': f'p{2 * n + 1}',
                         'child_ref_list': []})
    return {'dumped_at': '2026-03-05T08:00:00+0000',
            'objects': {'people': people, 'events': events, 'families': fams, 'places': []}}


def draw(generations, depth=2):
    folder = tempfile.mkdtemp()
    dump, out = os.path.join(folder, 't.json'), os.path.join(folder, 'fan.svg')
    with open(dump, 'w', encoding='utf-8') as fh:
        json.dump(tree(depth), fh)
    with contextlib.redirect_stdout(io.StringIO()), contextlib.redirect_stderr(io.StringIO()):
        assert F.main(['--dump', dump, '--root', 'I1', '--out', out, '--generations', str(generations)]) == 0
    with open(out, encoding='utf-8') as fh:
        return fh.read()


def labels(svg):
    """(rotation, size, text) of every cell label, the chart's own texts excluded."""
    found = []
    for m in re.finditer(r'<text transform="translate\([-\d.]+,[-\d.]+\) rotate\(([-\d.]+)\)"[^>]*'
                         r'font-size="([\d.]+)"[^>]*>(.*?)</text>', svg, re.S):
        text = re.sub(r'<[^>]+>', ' ', m.group(3))
        found.append((float(m.group(1)), float(m.group(2)), ' '.join(text.split())))
    return found


class WideCells(unittest.TestCase):
    def test_every_person_of_a_deep_fan_keeps_a_name_in_a_wide_cell(self):
        svg = draw(15)
        shown = ' '.join(text for _rot, _size, text in labels(svg))
        for n in range(1, 8):  # the root, two parents, four grandparents
            first = LONG[n % len(LONG)].split()[0]
            self.assertIn(first, shown, f'the cell of person {n} has no name: {shown[:300]}')

    def test_a_wide_cell_is_readable_and_not_upside_down(self):
        svg = draw(15)
        for rot, size, text in labels(svg):
            self.assertGreaterEqual(size, 12, f'a label was left at {size} px: {text}')
            self.assertFalse(90 < rot % 360 < 270, f'a label is upside down at {rot}: {text}')

    def test_the_rotation_keeps_a_radial_label_upright_on_every_side(self):
        """The radial layout's own rotation, on its own: a label on the left half is turned half a turn so it reads
        the same way as one on the right, and no label is ever left upside down."""
        for mid in (0, 22.5, 45, 89.9, 90.1, 112.5, 135, 157.5, 179, 180.5, 225, 269.9, 270.1, 315, 337.5):
            want = mid + 180 if 90 < mid % 360 < 270 else mid
            self.assertAlmostEqual(F.upright(mid), want, msg=f'mid {mid}')
        for mid in (90.1, 100, 135, 170, 179, 200, 250, 269.9):
            self.assertFalse(90 < F.upright(mid) % 360 < 270, f'a label at {mid} is still upside down')

    def test_a_deep_fan_keeps_every_name_too(self):
        """The outer rings of a deep fan are deep cells: the turned layout must not cost them a label."""
        svg = draw(4, depth=4)
        shown = ' '.join(text for _rot, _size, text in labels(svg))
        for n in range(1, 16):
            first = LONG[n % len(LONG)].split()[0]
            self.assertIn(first, shown, f'the cell of person {n} has no name')
