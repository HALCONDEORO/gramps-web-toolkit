"""A readback compares the names it means, not the shape the server keeps them in.

`alt_names` comes back in the server's own order and with one of the names marked `primary`, and neither is
something the write asked for: the list is by definition the names that are not the primary one. Comparing it as
it arrives reported a difference after a PUT that had landed, and a caller cannot tell a saved write from a lost
one, so it re-read, re-checked and in the end reported a false failure on a change that was already in the tree.
"""
import unittest

from gwt_apply.client import Client


def person(alternates, primary="García López, Ana"):
    return {"handle": "I1", "_class": "Person", "gender": 0,
            "primary_name": {"first_name": primary, "surname_list": [{"surname": "García"}]},
            "alternate_names": alternates}


def name(first, surnames, primary=False):
    return {"first_name": first, "primary": primary,
            "surname_list": [{"surname": one, "_class": "Surname"} for one in surnames]}


class ReadbackNames(unittest.TestCase):
    def test_the_order_of_the_alternate_names_is_not_a_difference(self):
        wanted = person([name("Ana", ["García"]), name("Ana María", ["García", "López"])])
        stored = person([name("Ana María", ["García", "López"]), name("Ana", ["García"])])
        self.assertEqual(Client._update_state(wanted), Client._update_state(stored))

    def test_the_primary_mark_on_one_of_them_is_not_a_difference(self):
        wanted = person([name("Ana", ["García"]), name("Ana María", ["García", "López"])])
        stored = person([name("Ana", ["García"], primary=True), name("Ana María", ["García", "López"])])
        self.assertEqual(Client._update_state(wanted), Client._update_state(stored))

    def test_the_order_of_the_surnames_is_not_a_difference(self):
        wanted = person([name("Ana María", ["García", "López"])])
        stored = person([name("Ana María", ["López", "García"])])
        self.assertEqual(Client._update_state(wanted), Client._update_state(stored))

    def test_a_name_that_is_missing_is_still_a_difference(self):
        wanted = person([name("Ana", ["García"]), name("Ana María", ["García", "López"])])
        stored = person([name("Ana", ["García"])])
        self.assertNotEqual(Client._update_state(wanted), Client._update_state(stored))

    def test_a_name_that_was_read_differently_is_still_a_difference(self):
        wanted = person([name("Ana", ["García"])])
        stored = person([name("Ana", ["García López"])])
        self.assertNotEqual(Client._update_state(wanted), Client._update_state(stored))

    def test_the_place_alt_names_list_is_compared_the_same_way(self):
        wanted = {"handle": "P1", "name": {"value": "Chançay"}, "alt_names": [{"value": "Chancay"}, {"value": "Chancey"}]}
        stored = {"handle": "P1", "name": {"value": "Chançay"}, "alt_names": [{"value": "Chancey"}, {"value": "Chancay"}]}
        self.assertEqual(Client._update_state(wanted), Client._update_state(stored))
