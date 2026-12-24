import unittest

from overlaps import mark


def phrase(start, end):
    middle = (start + end) / 2
    return {"start": start, "end": end, "words": [{"start": start, "end": middle}, {"start": middle, "end": end}]}


class MarkTests(unittest.TestCase):
    def test_marks_the_covered_words_and_their_phrase(self):
        first, second = mark([phrase(0, 2), phrase(5, 7)], [(1.5, 1.9)])
        self.assertEqual([w["overlap"] for w in first["words"]], [False, True])
        self.assertEqual((first["overlap"], second["overlap"]), (1.5, None))

    def test_marks_both_sides_of_an_interruption(self):
        self.assertEqual([p["overlap"] for p in mark([phrase(0, 2), phrase(2.1, 4)], [(1.8, 2.4)])], [1.8, 1.8])

    def test_a_place_without_text_goes_to_the_nearest_phrase(self):
        self.assertEqual([p["overlap"] for p in mark([phrase(0, 2), phrase(9, 10)], [(3, 4)])], [3, None])
        self.assertEqual(mark([], [(3, 4)]), [])


if __name__ == "__main__":
    unittest.main()
