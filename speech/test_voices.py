import unittest

import numpy as np

from voices import group, turns


def near(*angles):
    return np.array([[np.cos(a), np.sin(a)] for a in angles])


class GroupTests(unittest.TestCase):
    def test_finds_the_number_of_people(self):
        self.assertEqual(group(near(0, 1.5, .1, 1.6), np.ones(4) * 2, None).tolist(), [0, 1, 0, 1])
        self.assertEqual(set(group(near(0, .1, .2), np.ones(3) * 2, None).tolist()), {0})

    def test_keeps_the_number_of_people_it_was_given(self):
        self.assertEqual(len(set(group(near(0, .1, 1.0, 1.1, 2.4), np.ones(5) * 2, 2).tolist())), 2)

    def test_short_phrases_join_someone_but_never_become_a_person(self):
        self.assertEqual(group(near(0, .1, 1.5), np.array([2, 2, .3]), None).tolist(), [0, 0, 0])
        self.assertEqual(group(near(0), np.array([.3]), 3).tolist(), [0])


class TurnTests(unittest.TestCase):
    def test_a_turn_ends_with_a_sentence_or_a_pause(self):
        words = [("Ha.", 0, .4), ("Men", .5, .7), ("keldim", .75, 1), ("lekin", 1.6, 2)]
        found = turns([{"text": t, "start": s, "end": e} for t, s, e in words])
        self.assertEqual([[w["text"] for w in run] for run in found], [["Ha."], ["Men", "keldim"], ["lekin"]])


if __name__ == "__main__":
    unittest.main()
