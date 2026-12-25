"""The law base, its search, and the links from facts to articles."""
from __future__ import annotations

import unittest

from app.api.schemas.ai_analysis import AICandidateLegalDomain, AICaseFact, AICaseFactualSynthesis
from app.services.ai_law import laws
from app.services.ai_law.disputes import QUESTIONS
from app.services.ai_law.issues import ISSUES, issues_of
from app.services.ai_law.rag import retrieve_case_sources
from app.services.ai_law.uzbek import normalize, stems


def case(domain: str, *statements: str) -> AICaseFactualSynthesis:
    return AICaseFactualSynthesis(
        document_ids=["d"],
        facts=[AICaseFact(fact_id=str(i), statement=s, document_ids=["d"]) for i, s in enumerate(statements)],
        timeline=[], evidence_links=[], entities=[], amounts=[],
        candidate_legal_domains=[AICandidateLegalDomain(domain=domain, confidence=0.8, rationale="test")],
        legal_issues=[], retrieval_terms=[], uncertainties=[],
    )


class LawBaseTests(unittest.TestCase):
    def test_holds_the_official_words_with_a_link_to_the_article(self) -> None:
        article = laws.get("FK", "735")
        self.assertTrue(article.text.startswith("Qarz oluvchi olingan qarz summasini qarz shartnomasida"))
        self.assertRegex(article.url, r"^https://lex\.uz/docs/-180552#-\d+$")
        # 161 with a small 1 is its own article, not number 1611.
        self.assertIsNotNone(laws.get("OK", "161¹"))
        self.assertIsNone(laws.get("OK", "1611"))

    def test_no_page_furniture_got_into_the_texts(self) -> None:
        for junk in ("Oldingi tahrirga qarang", "Аудиони тинглаш", "LexUZ sharhi", "[OKOZ"):
            count = laws._db().execute("SELECT count(*) FROM articles WHERE text LIKE ?", (f"%{junk}%",)).fetchone()[0]
            self.assertEqual(count, 0, junk)

    def test_every_article_in_the_table_exists(self) -> None:
        missing = [key for entry in (*ISSUES, *QUESTIONS) for key in entry.articles if laws.get(*key.split(":")) is None]
        self.assertEqual(missing, [])

    def test_search_reads_both_alphabets(self) -> None:
        for query in ("qarz summasini qaytarish majburiyati", "қарз суммасини қайтариш мажбурияти"):
            self.assertEqual(laws.search(query, ["FK"], 1)[0][0].number, "735", query)

    def test_excerpt_is_a_part_of_the_article_unchanged(self) -> None:
        article = laws.get("FK", "733")
        excerpt = laws.excerpt(article, "tilxat yozib berdi")
        self.assertIn("tilxati", excerpt)
        self.assertLessEqual(set(excerpt.split("\n")) - {"…"}, set(article.text.split("\n")))


class UzbekTests(unittest.TestCase):
    def test_one_spelling_and_no_endings(self) -> None:
        self.assertEqual(normalize("Ўзбекистон ҚАРЗИ, to‘lov"), "o'zbekiston qarzi, to'lov")
        self.assertEqual(len(set(stems("qarzni qarzdorning qarzlari"))), 1)


class IssueTests(unittest.TestCase):
    def names(self, sentence: str, domain: str = "civil_debt") -> set[str]:
        return {article for issue in issues_of(sentence, [domain]) for article in issue.articles}

    def test_tells_paid_from_unpaid(self) -> None:
        self.assertIn("FK:736", self.names("Belgilangan muddatda qarz qaytarilmadi."))
        self.assertNotIn("FK:257", self.names("Belgilangan muddatda qarz qaytarilmadi."))
        self.assertIn("FK:257", self.names("15 000 000 so'mni iyulda naqd qaytarganman."))
        self.assertIn("FK:257", self.names("Ответчик вернул 15 000 000 сум."))
        self.assertNotIn("FK:257", self.names("Ответчик не вернул долг."))

    def test_a_question_is_not_a_fact(self) -> None:
        self.assertEqual(self.names("Javobgar, da'voni tan olasizmi?"), set())


class RetrievalTests(unittest.TestCase):
    def test_links_facts_to_the_articles_they_raise(self) -> None:
        sources = retrieve_case_sources(case(
            "civil_debt",
            "Tilxat bo'yicha 45 000 000 so'm qarz oldi.",
            "Pulni qaytarganman, akam guvoh bo'lgan.",
            "Kamera videoyozuvi sudga taqdim etildi.",
        ))
        facts = {source.source_id: source.fact_ids for source in sources}
        self.assertEqual(facts["FK:733"], ["0"])
        self.assertEqual(facts["FK:257"], ["1"])
        self.assertEqual(facts["FPK:56"], ["1"])
        self.assertNotIn("2", {fact for ids in facts.values() for fact in ids})
        # The law of the dispute comes before the rules of proof.
        codes = [source.source_id.split(":")[0] for source in sources]
        self.assertEqual(codes, sorted(codes, key=lambda code: code != "FK"))

    def test_an_unknown_kind_of_dispute_gets_no_law(self) -> None:
        self.assertEqual(retrieve_case_sources(case("unknown", "Qarz qaytarilmadi.")), [])


if __name__ == "__main__":
    unittest.main()
