import unittest

from phrases import phrases, spelling


def word(text, start, end):
    return {"text": text, "start": start, "end": end}


class SpellingTests(unittest.TestCase):
    def test_uses_the_alphabet_of_court_documents(self):
        for new, usual in (
            ("Şartnoma", "Shartnoma"), ("AQŞ", "AQSH"), ("töğri", "to'g'ri"), ("Öç", "O'ch"),
            ("daʼvogar", "da'vogar"), ("söm", "so'm"), ("договор", "договор"),
        ):
            self.assertEqual(spelling(new), usual)


class PhraseTests(unittest.TestCase):
    def test_splits_after_a_sentence_and_a_pause(self):
        found = phrases([word("Majlis", 0, .5), word("ochiq.", .6, 1), word("Rahmat.", 1.9, 2.3)])
        self.assertEqual([p["text"] for p in found], ["Majlis ochiq.", "Rahmat."])
        self.assertEqual((found[0]["start"], found[0]["end"]), (0, 1))

    def test_keeps_quick_sentences_together_but_splits_on_silence(self):
        found = phrases([word("Ha.", 0, .3), word("Roziman", .5, 1), word("lekin", 4, 4.4)])
        self.assertEqual([p["text"] for p in found], ["Ha. Roziman", "lekin"])

    def test_splits_when_the_speaker_changes(self):
        found = phrases([{**word("Tushundingizmi?", 0, .5), "speaker": 1}, {**word("Ha.", .6, .9), "speaker": 2}])
        self.assertEqual([p["speaker"] for p in found], ["Speaker 1", "Speaker 2"])


if __name__ == "__main__":
    unittest.main()
