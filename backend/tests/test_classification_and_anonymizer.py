"""Document typing and PII redaction in Uzbek (both scripts), Russian and English."""
from __future__ import annotations

import unittest

from app.core.enums import AnonymizationLabel, DocumentFileType, DocumentType
from app.services.ai_law.anonymizer import Anonymizer, anonymize
from app.services.classification_service import CONFIDENCE_UNKNOWN, classify


class ClassificationTests(unittest.TestCase):
    def test_file_names(self) -> None:
        cases = {
            "counterclaim.pdf": DocumentType.COUNTERCLAIM,
            "cassation_appeal.pdf": DocumentType.CASSATION_APPEAL,
            "additional_statement.pdf": DocumentType.ADDITIONAL_STATEMENT,
            "CourtDecision.pdf": DocumentType.COURT_DECISION,
            "da'vo_arizasi.pdf": DocumentType.CLAIM,
            "Shartnoma_12.docx": DocumentType.CONTRACT,
            "исковое_заявление.pdf": DocumentType.CLAIM,
            "ID_Abdullayev.jpg": DocumentType.PERSONAL_DOCUMENT,
        }
        for name, expected in cases.items():
            with self.subTest(name):
                self.assertEqual(classify(name, DocumentFileType.PDF).detected_type, expected)

    def test_heading_wins_over_file_name_and_labelled_fields(self) -> None:
        text = (
            "Toshkent shahar sudiga\nDa'vogar: Karimov R.\n"
            "DA’VO ARIZASI\nqarz shartnomasi bo'yicha qarzni undirish haqida"
        )
        result = classify("contract_scan.pdf", DocumentFileType.PDF, text)
        self.assertEqual(result.detected_type, DocumentType.CLAIM)

    def test_unknown_documents_are_reported_with_low_confidence(self) -> None:
        # "evidence" and "video" used to match the "id" keyword.
        for name in ("evidence_photo.pdf", "video.docx"):
            with self.subTest(name):
                result = classify(name, DocumentFileType.PDF)
                self.assertNotEqual(result.detected_type, DocumentType.PERSONAL_DOCUMENT)
                self.assertEqual(result.ai_confidence, CONFIDENCE_UNKNOWN)


class AnonymizerTests(unittest.TestCase):
    def test_identifiers_are_fully_redacted(self) -> None:
        text, entities = anonymize(
            "JSHSHIR 31234567890123, STIR 301234567, pasport AB1234567, tel +998 90 123-45-67"
        )
        self.assertNotRegex(text.replace("_1]", "]"), r"\d")
        self.assertEqual(
            {entity.label for entity in entities},
            {
                AnonymizationLabel.JSHSHIR,
                AnonymizationLabel.STIR,
                AnonymizationLabel.PASSPORT,
                AnonymizationLabel.PHONE,
            },
        )

    def test_names_and_addresses_in_both_scripts(self) -> None:
        for source, leaked in (
            ("Da'vogar Karimov Rustam Aliyevich", "Karimov"),
            ("KARIMOV RUSTAM ALIYEVICH", "KARIMOV"),
            ("Karimova Nilufar Anvar qizi", "Nilufar"),
            ("G‘ulomov Sherzod Baxtiyor o‘g‘li", "Sherzod"),
            ("Истец Каримов Рустам Алиевич", "Каримов"),
            ("Каримова Нилуфар Анвар қизи", "Нилуфар"),
            ("Судья Р.А. Каримов", "Каримов"),
            ("г. Ташкент, улица Навои, д. 5, кв. 12", "Навои"),
            ("Toshkent shahar, Amir Temur ko'chasi 15-uy", "Temur"),
        ):
            with self.subTest(source):
                self.assertNotIn(leaked, anonymize(source)[0])

    def test_amounts_dates_and_court_names_survive(self) -> None:
        for source in (
            "Qarz 150000000 so'm",
            "долг 123456789 сум",
            "17 800 000 so'm",
            "12.05.2024 sanasida",
            "Toshkent shahar Yunusobod tumani sudiga",
        ):
            with self.subTest(source):
                self.assertEqual(anonymize(source)[0], source)

    def test_placeholders_are_consistent_across_documents_of_a_case(self) -> None:
        anonymizer = Anonymizer()
        first, _ = anonymizer.anonymize("Karimov Rustam Aliyevich qarz oldi")
        second, entities = anonymizer.anonymize(
            "Saidova Lola Botirovna guvoh. Karimov Rustam Aliyevich tan oldi"
        )
        self.assertEqual(first, "[FISH_1] qarz oldi")
        self.assertEqual(second, "[FISH_2] guvoh. [FISH_1] tan oldi")
        self.assertEqual(len(entities), 1)


if __name__ == "__main__":
    unittest.main()
