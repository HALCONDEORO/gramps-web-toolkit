"""Lote 27: las notas de canon no se leen como estado de punta, y los dos estados de esta semana se pintan."""
import os
import sys
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import gwt_fan as F
import gwt_siblings as sib
from test_gwt_fan import build

CANON = ('[Canon R000055] Padre biológico | Estado: Documentado | Confianza: Alta | Cita: C000166 | '
         'Acta inventada de 24/07/1832, pueblo de Zorvalo')
TIP = ('Estado: {estado} | Ámbito: punta sosa 4, acta inventada | Fuentes y años: fondo inventado 1550-1560 | '
       'Fecha de cierre: 31/12/2026 | Motivo: inventado')


def tree_with(notes):
    """The invented tree with one private note per entry, hung on the person given."""
    data = build()
    objs = data['objects']
    people = {p['gramps_id']: p for p in objs['people']}
    made = []
    for number, (gid, text) in enumerate(notes):
        handle = f'note{number}'
        made.append({'handle': handle, 'gramps_id': f'N{number}', 'private': True, 'text': {'string': text}})
        people[gid].setdefault('note_list', []).append({'ref': handle})
    objs['notes'] = made
    return objs


class CanonNotesTest(unittest.TestCase):
    def test_a_canon_note_is_not_a_state_note_and_does_not_warn(self):
        objs = tree_with([('I6', CANON)])
        noted, warnings = F.states_from_notes(objs, sib.Tree(objs))
        self.assertEqual(warnings, [])       # before: 'unknown estado documentado' on every canon note
        self.assertNotIn('I6', noted)        # and it never painted the tip

    def test_a_canon_note_saying_probable_is_not_a_state_note_either(self):
        objs = tree_with([('I6', '[Canon R000179] Pariente | Estado: Probable | Confianza: Media | Cita: C000311')])
        noted, warnings = F.states_from_notes(objs, sib.Tree(objs))
        self.assertEqual(warnings, [])
        self.assertNotIn('I6', noted)

    def test_a_note_with_a_closure_date_is_still_a_state_note(self):
        self.assertEqual(F.note_state('Estado: PEDIDA | Fecha de cierre: 01/12/2026')[0], 'pedida')

    def test_an_unknown_state_in_a_state_note_still_stops(self):
        with self.assertRaises(SystemExit):
            F.note_state('Estado: MAS O MENOS | Ámbito: punta sosa 4 | Fecha de cierre: 01/12/2026')


class NewStatesTest(unittest.TestCase):
    def test_the_two_states_of_this_week_are_known_and_have_a_colour_and_a_label(self):
        for raw, key in (('AGOTADA-LIMITE-ARCHIVO', 'agotada'), ('BLOQUEADA-CON-LOCALIZADOR', 'bloqueadaloc')):
            self.assertEqual(F.note_state(TIP.format(estado=raw))[0], key)
            self.assertIn(key, F.STATE_FILL)
            self.assertIn(key, F.STATE_LABEL)
            self.assertIn(key, F.STATE_ORDER)

    def test_they_are_painted_on_the_tip(self):
        objs = tree_with([('I6', TIP.format(estado='AGOTADA-LIMITE-ARCHIVO')),
                          ('I4', TIP.format(estado='BLOQUEADA-CON-LOCALIZADOR'))])
        noted, warnings = F.states_from_notes(objs, sib.Tree(objs))
        self.assertEqual(warnings, [])
        self.assertEqual(noted['I6'][0], 'agotada')
        self.assertEqual(noted['I4'][0], 'bloqueadaloc')

    def test_the_new_colours_are_not_the_amber_or_the_gap(self):
        amber = '#ffbf00'
        for key in ('agotada', 'bloqueadaloc'):
            self.assertNotEqual(F.STATE_FILL[key].lower(), amber)
            self.assertNotIn(F.STATE_FILL[key].lower(), ('#4b5563', '#374151'))
