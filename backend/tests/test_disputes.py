"""Who said what, what is admitted, what is disputed, and what is missing."""
from __future__ import annotations

import unittest

from app.api.schemas.ai_analysis import AICaseDocumentInput, AICaseFactualSynthesis
from app.services.ai_law.case_synthesis import reason_case_locally, synthesize_case_locally
from app.services.ai_law.money import money_in
from app.services.ai_law.statements import read

CLAIM = (
    "DA'VO ARIZASI\nJavobgar 2025-yil 10-martda da'vogardan 45 000 000 so'm qarz oldi. "
    "Belgilangan muddatda qarz qaytarilmadi. Suddan qarzni undirishni so'rayman."
)
TURNS = [
    ("Sudya", "Da'vogar, talabingizni ayting."),
    ("Da'vogar", "Men unga 45 000 000 so'm qarz berdim, tilxat yozib berdi."),
    ("Sudya", "Javobgar, pulni qaytarganmisiz?"),
    ("Javobgar", "Pulni olganman, lekin 15 000 000 so'mni iyulda naqd qaytarganman."),
    ("Da'vogar", "Yo'q, menga hech qanday pul qaytarilmagan."),
    ("Javobgar", "Akam guvoh bo'lgan, o'sha yerda edi."),
]


def paper(name: str, text: str) -> AICaseDocumentInput:
    return AICaseDocumentInput(document_id=name, filename=f"{name}.docx", text=text)


def hearing(turns, name: str = "hearing") -> AICaseDocumentInput:
    lines = [f"{who}   00:{i:02d}\n{words}" for i, (who, words) in enumerate(turns)]
    return paper(name, "Majlis bayonnomasi loyihasi\n" + "\n".join(lines))


def question(synthesis: AICaseFactualSynthesis, name: str):
    return next(q for q in synthesis.questions if q.name == name)


class StatementTests(unittest.TestCase):
    def test_a_hearing_is_read_turn_by_turn_with_roles(self) -> None:
        record = read(hearing(TURNS))
        self.assertTrue(record.is_hearing)
        self.assertEqual([s.role for s in record.statements[:3]], ["judge", "claimant", "judge"])
        self.assertEqual((record.statements[1].speaker, record.statements[1].time), ("Da'vogar", "00:01"))

    def test_unnamed_voices_get_roles_from_how_the_judge_addresses_them(self) -> None:
        alias = {"Sudya": "1-soʻzlovchi", "Da'vogar": "2-soʻzlovchi", "Javobgar": "3-soʻzlovchi"}
        record = read(hearing([(alias[who], words) for who, words in TURNS]))
        roles = {s.speaker: s.role for s in record.statements}
        self.assertEqual(roles, {"1-soʻzlovchi": "judge", "2-soʻzlovchi": "claimant", "3-soʻzlovchi": "respondent"})
        self.assertTrue(record.guessed)

    def test_the_title_tells_whose_word_a_paper_is(self) -> None:
        self.assertEqual(read(paper("a", CLAIM)).statements[-1].role, "claimant")
        self.assertEqual(read(paper("b", "TILXAT\nMen 5 000 000 so'm qarz oldim.")).statements[-1].role, "document")


class DisputeTests(unittest.TestCase):
    def test_admitted_loan_and_disputed_repayment(self) -> None:
        synthesis = synthesize_case_locally([paper("claim", CLAIM), hearing(TURNS)])
        loan, repaid = question(synthesis, "Qarz berilganmi?"), question(synthesis, "Qarz qaytarilganmi?")
        self.assertEqual((loan.status, loan.amount), ("agreed", "45 000 000 so'm"))
        self.assertEqual((repaid.status, repaid.amount), ("disputed", "15 000 000 so'm"))
        roles = {fact.fact_id: fact.role for fact in synthesis.facts}
        self.assertEqual({roles[i] for i in repaid.yes}, {"respondent"})
        self.assertEqual({roles[i] for i in repaid.no}, {"claimant"})
        self.assertIn("30 000 000 so'm", repaid.note)
        self.assertTrue(any("tilxat yoki bank hujjati topilmadi" in gap for gap in repaid.missing))
        self.assertTrue(any("Guvoh tilga olingan" in gap for gap in repaid.missing))
        # The respondent did speak, so nobody may claim he was silent.
        self.assertFalse(any("e'tirozi" in gap for gap in synthesis.uncertainties))
        self.assertEqual(
            reason_case_locally(synthesis, []).primary_conclusion,
            "45 000 000 so'm qarz berilgani tan olingan. 15 000 000 so'm qaytarilgani bahsli.",
        )

    def test_without_a_hearing_nothing_is_called_admitted(self) -> None:
        synthesis = synthesize_case_locally([paper("claim", CLAIM), paper("receipt", "TILXAT\nMen 45 000 000 so'm qarz oldim.")])
        self.assertEqual(question(synthesis, "Qarz berilganmi?").status, "documented")
        self.assertEqual(question(synthesis, "Qarz qaytarilganmi?").status, "unproven")
        self.assertIn("Javobgarning e'tirozi yoki tushuntirishi topilmadi.", synthesis.uncertainties)

    def test_a_bare_no_answers_the_question_before_it(self) -> None:
        synthesis = synthesize_case_locally([
            paper("claim", "DA'VO ARIZASI\nMen ishdan bo'shatildim, ishga tiklashni so'rayman."),
            hearing([("Sudya", "Yozma ogohlantirish berilganmi?"), ("Javobgar", "Yo'q.")]),
        ])
        point = question(synthesis, "Bo'shatish tartibiga rioya qilinganmi?")
        fact = next(f for f in synthesis.facts if f.fact_id in point.no)
        self.assertEqual((fact.statement, fact.answers), ("Yo'q.", "Yozma ogohlantirish berilganmi?"))

    def test_the_judges_words_are_never_evidence(self) -> None:
        synthesis = synthesize_case_locally([paper("claim", CLAIM), hearing(TURNS)])
        self.assertNotIn("judge", {fact.role for fact in synthesis.facts})
        self.assertFalse(any(fact.statement.endswith("?") for fact in synthesis.facts))

    def test_russian_and_a_repayment_that_admits_the_loan(self) -> None:
        synthesis = synthesize_case_locally([
            paper("claim", "ИСКОВОЕ ЗАЯВЛЕНИЕ\nОтветчик взял в долг 20 000 000 сум. Долг не возвращён."),
            hearing([("Судья", "Ответчик, вы признаёте иск?"), ("Ответчик", "Нет, не признаю."), ("Ответчик", "Я всё вернул в августе.")]),
        ])
        self.assertEqual(question(synthesis, "Qarz berilganmi?").status, "agreed")
        self.assertEqual(question(synthesis, "Qarz qaytarilganmi?").status, "disputed")
        self.assertEqual(question(synthesis, "Javobgar da'voni tan oladimi?").status, "disputed")

    def test_unpaid_tax_is_not_a_loan(self) -> None:
        synthesis = synthesize_case_locally([paper("claim", "DA'VO ARIZASI\nKorxonaning 12 500 000 so'm soliq qarzdorligi bor. Soliq to'lanmagan.")])
        self.assertEqual(synthesis.candidate_legal_domains[0].domain, "tax")


def after_claim(words: str, claim: str = CLAIM) -> AICaseFactualSynthesis:
    """The claim, then one answer of the respondent in court."""
    return synthesize_case_locally([paper("claim", claim), hearing([("Sudya", "Javobgar, nima deysiz?"), ("Javobgar", words)])])


class MeaningTests(unittest.TestCase):
    """What was said must never turn into its opposite."""

    def test_a_denial_of_the_loan_is_never_an_admission(self) -> None:
        for words in (
            "Men qarz olganim yo'q.", "Men undan pulni olganim yo'q.", "Men hech qachon qarz olgan emasman.",
            "Мен қарз олганим йўқ.", "Men undan qarz olmadim.", "Я не занимал у него денег.",
        ):
            self.assertEqual(question(after_claim(words), "Qarz berilganmi?").status, "disputed", words)

    def test_not_repaid_is_not_repaid(self) -> None:
        for words in ("Qarzni qaytarganim yo'q.", "Я не возвращал долг.", "Долг так и не был возвращён мной."):
            self.assertEqual(question(after_claim(words), "Qarz qaytarilganmi?").status, "unproven", words)

    def test_repaid_stays_repaid_next_to_another_negative(self) -> None:
        for words in (
            "Pulni to'liq qaytarganman, lekin u menga tilxatni qaytarib bermadi.",
            "Da'vogar qarz qaytarilmagan deydi, lekin men hammasini qaytarganman.",
            "Я не согласен, я всё вернул в августе.", "Я вернул долг через неделю после займа.",
            "Я несколько раз возвращал деньги, всего вернул 45 000 000 сум.",
        ):
            self.assertEqual(question(after_claim(words), "Qarz qaytarilganmi?").status, "disputed", words)

    def test_the_claimant_confirms_a_part(self) -> None:
        for claim in (
            "DA'VO ARIZASI\nJavobgar mendan 50 000 000 so'm qarz oldi. Javobgar 20 000 000 so'm qaytardi, qolgan 30 000 000 so'mni qaytarmadi.",
            "DA'VO ARIZASI\nJavobgar mendan 50 000 000 so'm qarz oldi. Javobgar 20 000 000 so'm qaytardi. Qolgan 30 000 000 so'mni qaytarmadi.",
        ):
            repaid = question(synthesize_case_locally([paper("claim", claim)]), "Qarz qaytarilganmi?")
            self.assertEqual((repaid.status, repaid.amount, repaid.note), ("agreed", "20 000 000 so'm", "Qolgan qarz 30 000 000 so'm."))
            everything = question(after_claim("Men hammasini qaytarganman.", claim), "Qarz qaytarilganmi?")
            self.assertEqual((everything.status, everything.amount, everything.note), ("disputed", "30 000 000 so'm", None))

    def test_what_is_left_of_a_debt_is_not_another_debt(self) -> None:
        def kinds(*papers: str) -> dict[str, str]:
            synthesis = synthesize_case_locally([paper(f"p{i}", text) for i, text in enumerate(papers)])
            differs = "turlicha" in reason_case_locally(synthesis, []).primary_conclusion
            return {a.amount: a.amount_type for a in synthesis.amounts} | {"differs": differs}

        lent = "TILXAT\nMen 45 000 000 so'm qarz oldim."
        named = kinds("DA'VO ARIZASI\nJavobgar 45 000 000 so'm qarz oldi, 15 000 000 so'm qaytardi. "
                      "Qolgan 30 000 000 so'm qarz to'lanmagan.", lent)
        self.assertEqual((named["45 000 000 so'm"], named["30 000 000 so'm"]), ("debt", "debt_rest"))
        self.assertFalse(named["differs"])
        # Nobody says "left": it is 45 without the 15 given back.
        counted = kinds("DA'VO ARIZASI\nJavobgar 45 000 000 so'm qarz oldi. U 15 000 000 so'm qaytardi. "
                        "Suddan 30 000 000 so'm asosiy qarzni undirishni so'rayman.", lent)
        self.assertEqual(counted["30 000 000 so'm"], "debt_rest")
        self.assertFalse(counted["differs"])
        russian = kinds("ИСКОВОЕ ЗАЯВЛЕНИЕ\nОтветчик взял в долг 45 000 000 сум. Вернул 15 000 000 сум. "
                        "Остаток долга составляет 30 000 000 сум.")
        self.assertEqual(russian["30 000 000 so'm"], "debt_rest")
        self.assertFalse(russian["differs"])

    def test_papers_that_name_different_loans_still_differ(self) -> None:
        claim = "DA'VO ARIZASI\nJavobgar 45 000 000 so'm qarz oldi. Suddan qarzni undirishni so'rayman."
        for receipt, objection in (
            ("TILXAT\nMen 40 000 000 so'm qarz oldim.", ""),
            # 45 without 15 is 30, but the receipt says 30 was lent.
            ("TILXAT\nMen 30 000 000 so'm qarz oldim.", "E'TIROZ\nMen 15 000 000 so'mni qaytarganman."),
        ):
            papers = [paper(f"p{i}", text) for i, text in enumerate((claim, receipt, objection)) if text]
            conclusion = reason_case_locally(synthesize_case_locally(papers), []).primary_conclusion
            self.assertIn("turlicha", conclusion, receipt)

    def test_a_lonely_rest_is_the_debt(self) -> None:
        synthesis = synthesize_case_locally([paper("a", "DA'VO ARIZASI\nJavobgar qolgan 30 000 000 so'm qarzni qaytarmadi.")])
        self.assertEqual([(a.amount, a.amount_type) for a in synthesis.amounts], [("30 000 000 so'm", "debt")])

    def test_a_retold_word_is_nobodys_admission(self) -> None:
        synthesis = synthesize_case_locally([paper("claim", CLAIM.replace("qaytarilmadi", "berilmadi") + " Javobgar pulni qaytardim deydi.")])
        self.assertNotIn("agreed", [q.status for q in synthesis.questions])

    def test_forced_absence_is_not_misconduct(self) -> None:
        for claim in (
            "DA'VO ARIZASI\nMeni ishdan bo'shatishdi. Ishga tiklashni va majburiy progul kunlari uchun ish haqini so'rayman.",
            "ИСКОВОЕ ЗАЯВЛЕНИЕ\nМеня уволили. Прошу взыскать зарплату за время вынужденного прогула.",
            "DA'VO ARIZASI\nMehnat intizomini buzganlik uchun meni ishdan bo'shatishdi.",
        ):
            synthesis = synthesize_case_locally([paper("claim", claim), paper("answer", "E'TIROZ\nDa'vogar ishga kechikib kelgan.")])
            self.assertEqual(question(synthesis, "Xodim mehnat intizomini buzganmi?").status, "claimed", claim)

    def test_whose_word_an_objection_is(self) -> None:
        for title, role in (
            ("DA'VO ARIZASIGA E'TIROZ", "respondent"), ("ВОЗРАЖЕНИЕ\nна исковое заявление", "respondent"),
            ("E'TIROZ\nDa'vogarning da'vo arizasi bilan tanishib chiqdim.", "respondent"), ("DA'VO ARIZASIGA\nE'TIROZ", "respondent"),
            ("Sud ajrimi\nDa'vogarning da'vo arizasi ko'rib chiqildi.", "document"),
            ("ИСКОВОЕ ЗАЯВЛЕНИЕ", "claimant"), ("Даъво аризаси", "claimant"),
        ):
            self.assertEqual(read(paper("a", f"{title}\nMen qarzni qaytarganman.")).statements[-1].role, role, title)


class SubjectTests(unittest.TestCase):
    def test_damage_and_defects_are_not_loans_or_marriages(self) -> None:
        for text in (
            "ИСКОВОЕ ЗАЯВЛЕНИЕ\nОтветчик затопил квартиру. Ответчик долгое время уклоняется от возмещения и ничего не платил.",
            "ИСКОВОЕ ЗАЯВЛЕНИЕ\nЯ купил телефон, обнаружился брак экрана.",
            "DA'VO ARIZASI\nJavobgar mashinamga zarar yetkazdi. Mashinani tuzatish uchun qarz oldim.",
        ):
            self.assertEqual(synthesize_case_locally([paper("claim", text)]).candidate_legal_domains[0].domain, "unknown", text)
        divorce = synthesize_case_locally([paper("claim", "ИСКОВОЕ ЗАЯВЛЕНИЕ\nПрошу расторгнуть брак с ответчиком.")])
        self.assertEqual(divorce.candidate_legal_domains[0].domain, "family")

    def test_the_deadline_is_found_however_it_is_written(self) -> None:
        gap = "Qarzni qaytarish muddati aniqlanmadi."
        for words, missing in (
            ("Qarzni 2024-yil 5-sentabrgacha qaytarishi kerak edi.", False), ("Обязался вернуть долг до 5 сентября 2024 года.", False),
            ("Qarzni 10.09.2025 gacha qaytaradi.", False), ("Ariza 10.09.2025 kuni berildi.", True),
        ):
            synthesis = synthesize_case_locally([paper("claim", f"DA'VO ARIZASI\nJavobgar mendan qarz oldi. {words}")])
            self.assertEqual(gap in synthesis.uncertainties, missing, words)


class OddFileTests(unittest.TestCase):
    def test_a_receipt_or_a_long_table_does_not_break_the_case(self) -> None:
        receipt = "Guruch 2 kg\nGo'sht 1 kg\nSabzi 1 kg\nPiyoz 1 kg"
        bank = "\n".join(f"05.03.2025 to'lov {n} raqamli hisobdan 4500000 so'm kirim" for n in range(200))
        glued = " ".join(f"to'lov {n} raqamli hisobdan 4500000 so'm kirim" for n in range(300))
        synthesis = synthesize_case_locally([paper("claim", CLAIM), paper("shop", receipt), paper("bank", bank), paper("glued", glued)])
        self.assertEqual({i for fact in synthesis.facts for i in fact.document_ids}, {"claim", "shop", "bank", "glued"})


class MoneyTests(unittest.TestCase):
    def test_reads_digits_and_words(self) -> None:
        for text, value in (
            ("15 000 000 so'mni qaytardi", 15_000_000), ("1,5 million so'm", 1_500_000),
            ("o'ttiz besh million so'm", 35_000_000), ("двадцать миллионов отдал", 20_000_000), ("yetti yuz ming so'm", 700_000),
        ):
            self.assertEqual(money_in(text), [value], text)
        self.assertEqual(money_in("2025-yil 10-martda ikki marta keldi"), [])

    def test_years_and_foreign_money_are_not_sums_in_soum(self) -> None:
        for text, values in (
            ("В 2024 году сумма долга составила 50 000 000 сум.", [50_000_000]), ("2024 yil summasi 50 000 000 so'm", [50_000_000]),
            ("2 million AQSH dollari qarz oldi", []), ("ikki million dollar", []), ("50 000 000,00 so'm", [50_000_000]),
            ("45.000 ming so'm", [45_000_000]), ("1.500.000 ming so'm", [1_500_000_000]), ("1.500 mln so'm", [1_500_000]),
        ):
            self.assertEqual(money_in(text), values, text)


if __name__ == "__main__":
    unittest.main()
