import unittest

import numpy as np

from listening import Window, fewest_people
from voices import changes_of_voice, closeness, group, heard_in, turns


def alike(*angles):
    voices = np.array([[np.cos(a), np.sin(a)] for a in angles])
    return voices @ voices.T


def said(*items):
    return [{"text": text, "start": start, "end": end} for text, start, end in items]


def window(*spans, start=0.0):
    """Ten seconds at 10 frames a second; spans are (voice, from, to)."""
    voices = np.zeros((100, 3), bool)
    for voice, begin, end in spans:
        voices[int(begin * 10) : int(end * 10), voice] = True
    return Window(start, voices, np.zeros(100))


class GroupTests(unittest.TestCase):
    def test_finds_the_number_of_people(self):
        self.assertEqual(group(alike(0, 1.5, .1, 1.6), np.ones(4) * 2, None).tolist(), [0, 1, 0, 1])
        self.assertEqual(set(group(alike(0, .1, .2), np.ones(3) * 2, None).tolist()), {0})

    def test_keeps_the_number_of_people_it_was_given(self):
        self.assertEqual(len(set(group(alike(0, .1, 1.0, 1.1, 2.4), np.ones(5) * 2, 2).tolist())), 2)

    def test_two_voices_heard_side_by_side_are_never_joined_into_one(self):
        self.assertEqual(group(alike(0, .5, .05, .55), np.ones(4) * 2, None, fewest=2).tolist(), [0, 1, 0, 1])

    def test_short_phrases_join_someone_but_never_become_a_person(self):
        self.assertEqual(group(alike(0, .1, 1.5), np.array([2, 2, .3]), None).tolist(), [0, 0, 0])
        self.assertEqual(group(alike(0), np.array([.3]), 3).tolist(), [0])


class ListeningTests(unittest.TestCase):
    def test_counts_people_heard_side_by_side(self):
        talk = window((0, 0, 4), (1, 4, 8))
        self.assertEqual(fewest_people([talk, talk]), 2)
        self.assertEqual(fewest_people([window((0, 0, 9))] * 3), 1)
        # A cough or one odd window is not a second person.
        self.assertEqual(fewest_people([window((0, 0, 9), (1, 9, 9.4))] * 3), 1)
        self.assertEqual(fewest_people([window((0, 0, 9))] * 9 + [talk]), 1)
        self.assertEqual(fewest_people([]), 1)


class TurnTests(unittest.TestCase):
    def test_a_turn_ends_with_a_sentence_or_a_pause(self):
        words = said(("Ha.", 0, .4), ("Men", .5, .7), ("keldim", .75, 1), ("lekin", 1.6, 2))
        self.assertEqual(turns(words), [[0], [1, 2], [3]])

    def test_a_turn_ends_where_the_voice_changes_without_any_pause(self):
        words = said(("to'ladingizmi", 0, 1), ("yo'q", 1.05, 1.4), ("hali", 1.45, 2))
        heard = heard_in([window((0, 0, 1), (1, 1.02, 2.5))], words)
        self.assertEqual(turns(words, changes_of_voice(heard, 3)), [[0], [1, 2]])
        near = closeness(heard, [[0], [1, 2]])
        self.assertEqual((near[0, 1], near[1, 1]), (-1, 1))


if __name__ == "__main__":
    unittest.main()
