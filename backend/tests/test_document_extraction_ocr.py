"""Unit regression coverage for the AI document-extraction decision tree."""
from __future__ import annotations

import shutil
import tempfile
import threading
import unittest
from io import BytesIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import fitz
from PIL import Image, ImageDraw, ImageFont

from app.services.ai_law.document_loader import (
    DocumentExtractionError,
    ExtractedDocumentText,
    extract_text_for_analysis,
)

from app.services.ocr import engine as ocr
from app.services.ocr.engine import OcrEngine, OcrOutput, OcrUnavailable, _IndraBackend, _StubBackend, _TesseractBackend
from app.services.ocr.parsers.pdf_parser import pdf_parser


def _font() -> ImageFont.FreeTypeFont:
    for candidate in (
        "/System/Library/Fonts/Supplemental/Arial.ttf",
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    ):
        if Path(candidate).exists():
            return ImageFont.truetype(candidate, 56)
    raise unittest.SkipTest("a TrueType font is required to build OCR fixtures")


def _text_image(image_format: str) -> bytes:
    image = Image.new("RGB", (1600, 480), "white")
    ImageDraw.Draw(image).multiline_text(
        (60, 60),
        "FAYSAL OCR CLAIM\nDEBT CONTRACT REVIEW\nAMOUNT 1500000 UZS",
        fill="black",
        font=_font(),
        spacing=24,
    )
    data = BytesIO()
    image.save(data, image_format)
    return data.getvalue()


def _text_pdf() -> bytes:
    pdf = fitz.open()
    page = pdf.new_page()
    page.insert_text(
        (72, 72),
        "Da'vo arizasi qarzdorlikni undirish va shartnoma majburiyati.",
    )
    data = pdf.tobytes()
    pdf.close()
    return data


def _scanned_pdf() -> bytes:
    image_bytes = _text_image("PNG")
    pdf = fitz.open()
    page = pdf.new_page(width=1200, height=420)
    page.insert_image(page.rect, stream=image_bytes)
    data = pdf.tobytes()
    pdf.close()
    return data


class DocumentExtractionDecisionTests(unittest.IsolatedAsyncioTestCase):
    async def _write_and_extract(self, filename: str, content: bytes):
        with tempfile.TemporaryDirectory() as temp_dir:
            path = Path(temp_dir) / filename
            path.write_bytes(content)
            return await extract_text_for_analysis(content, path, filename)

    async def test_text_pdf_uses_fast_parser_without_ocr(self) -> None:
        with patch(
            "app.services.ai_law.document_loader._extract_with_local_ocr",
            new_callable=AsyncMock,
        ) as ocr:
            result = await self._write_and_extract("text.pdf", _text_pdf())

        self.assertEqual(result.extraction_method, "text")
        self.assertFalse(result.ocr_used)
        self.assertIn("qarzdorlik", result.text)
        ocr.assert_not_awaited()

    async def test_scanned_pdf_falls_back_to_ocr(self) -> None:
        expected = ExtractedDocumentText(
            "FAYSAL OCR CLAIM DEBT CONTRACT REVIEW AMOUNT 1500000 UZS",
            1,
            "ocr",
            True,
        )
        with patch(
            "app.services.ai_law.document_loader._extract_with_local_ocr",
            new_callable=AsyncMock,
            return_value=expected,
        ) as ocr:
            result = await self._write_and_extract("scanned.pdf", _scanned_pdf())

        self.assertEqual(result, expected)
        ocr.assert_awaited_once()

    async def test_jpg_uses_ocr_not_binary_utf8_decode(self) -> None:
        expected = ExtractedDocumentText("OCR text from JPG document", 1, "ocr", True)
        with patch(
            "app.services.ai_law.document_loader._extract_with_local_ocr",
            new_callable=AsyncMock,
            return_value=expected,
        ) as ocr:
            result = await self._write_and_extract("scan.jpg", _text_image("JPEG"))

        self.assertEqual(result, expected)
        ocr.assert_awaited_once()

    async def test_png_uses_ocr_not_binary_utf8_decode(self) -> None:
        expected = ExtractedDocumentText("OCR text from PNG document", 1, "ocr", True)
        with patch(
            "app.services.ai_law.document_loader._extract_with_local_ocr",
            new_callable=AsyncMock,
            return_value=expected,
        ) as ocr:
            result = await self._write_and_extract("scan.png", _text_image("PNG"))

        self.assertEqual(result, expected)
        ocr.assert_awaited_once()

    async def test_empty_ocr_text_is_controlled_extraction_error(self) -> None:
        with patch(
            "app.services.ai_law.document_loader.process_document",
            new_callable=AsyncMock,
            return_value={"pages": [{"text": ""}]},
        ):
            with self.assertRaisesRegex(DocumentExtractionError, "ocr_text_is_empty"):
                await self._write_and_extract("blank.png", _text_image("PNG"))

    async def test_a_scanned_page_among_typed_ones_is_read_too(self) -> None:
        pdf = fitz.open()
        pdf.new_page().insert_text((72, 72), "Da'vo arizasi qarzdorlikni undirish va shartnoma majburiyati.")
        scan = pdf.new_page(width=1200, height=420)
        scan.insert_image(scan.rect, stream=_text_image("PNG"))
        scan.insert_text((20, 410), "Scanned with CamScanner")
        content = pdf.tobytes()
        pdf.close()
        read = OcrOutput(text="TILXAT 45 000 000 so'm qarz oldim", confidence=0.9, engine="tesseract")
        with patch("app.services.ocr_service.ocr_engine.recognize", return_value=read) as recognize:
            result = await self._write_and_extract("mixed.pdf", content)
        self.assertEqual(recognize.call_count, 1)
        self.assertIn("qarzdorlikni undirish", result.text)
        self.assertIn("45 000 000", result.text)
        self.assertTrue(result.ocr_used)


class ScannedPageTests(unittest.TestCase):
    def test_the_page_picture_loses_nothing(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "scan.pdf"
            path.write_bytes(_scanned_pdf())
            picture = Path(pdf_parser.parse(str(path)).pages[0].image_path)
            self.addCleanup(shutil.rmtree, picture.parent)
            with fitz.open(path) as pdf, Image.open(picture) as saved:
                page = pdf[0].get_pixmap(dpi=200)
                self.assertEqual((saved.size, saved.tobytes()), ((page.width, page.height), page.samples))


class EngineTests(unittest.TestCase):
    def _engine(self, backend) -> OcrEngine:
        engine = OcrEngine()
        engine._current_backend = lambda *_args, **_kwargs: backend
        return engine

    def test_lines_and_paragraphs_survive(self) -> None:
        words = [("DA'VO", 1, 1, 1), ("ARIZASI", 1, 1, 1), ("Da'vogar:", 2, 1, 1), ("Karimov", 2, 1, 1), ("Javobgar:", 2, 1, 2), ("Aliyev", 2, 1, 2)]
        data = {
            "text": [w[0] for w in words], "conf": [95] * 6, "left": [1] * 6, "top": [1] * 6, "width": [1] * 6, "height": [1] * 6,
            "block_num": [w[1] for w in words], "par_num": [w[2] for w in words], "line_num": [w[3] for w in words],
        }
        backend = _TesseractBackend.__new__(_TesseractBackend)
        backend.lang = "uzb"
        backend._pt = SimpleNamespace(image_to_data=lambda *_a, **_k: data, Output=SimpleNamespace(DICT="dict"))
        out = backend._ocr_image(Image.new("RGB", (100, 100)), 3)
        self.assertEqual(out.text, "DA'VO ARIZASI\n\nDa'vogar: Karimov\nJavobgar: Aliyev")

    def test_no_copy_of_a_small_scan_is_left(self) -> None:
        seen: list[str] = []
        backend = SimpleNamespace(name="fake", run=lambda path: seen.append(path) or OcrOutput(text="x"))
        with tempfile.TemporaryDirectory() as folder:
            photo = Path(folder) / "small.png"
            Image.new("RGB", (300, 200), "white").save(photo)
            self._engine(backend).recognize(photo)
            self.assertNotEqual(seen, [str(photo)])  # an enlarged copy was read
            self.assertEqual([p.name for p in Path(folder).iterdir()], ["small.png"])

    def test_a_missing_language_is_an_error_not_an_empty_page(self) -> None:
        with self.assertRaises(OcrUnavailable):
            self._engine(_StubBackend("uzb")).recognize("scan.png")
        self.assertFalse(self._engine(SimpleNamespace(name="tesseract", complete=False)).is_real)


def _line(text: str, top: int, conf: float = 0.9) -> SimpleNamespace:
    return SimpleNamespace(text=text, conf=conf, box=[10, top, 90, top + 10])


class IndraTests(unittest.TestCase):
    """The main reader, and Tesseract behind it."""

    def _read(self, ocr_page) -> OcrOutput:
        backend = _IndraBackend.__new__(_IndraBackend)
        backend.lang, backend._lock = "uzb", threading.Lock()
        backend._model = SimpleNamespace(ocr=ocr_page)
        engine = OcrEngine()
        engine._current_backend = lambda *_args, **_kwargs: backend
        spare = SimpleNamespace(name="tesseract", wants_preprocess=False, run=lambda _path: OcrOutput(text="zaxira", engine="tesseract"))
        with tempfile.TemporaryDirectory() as folder, patch.object(ocr, "_TesseractBackend", lambda _lang: spare):
            photo = Path(folder) / "scan.png"
            Image.new("RGB", (100, 200), "white").save(photo)
            return engine.recognize(photo)

    def test_lines_paragraphs_and_the_letter_of_soum(self) -> None:
        lines = [_line("ТИЛХАТ", 10), _line("Мен 45 000 000 сӱм", 50), _line("қарз олдим.", 62), _line("###", 74, conf=0.1)]
        out = self._read(lambda _image: SimpleNamespace(lines=lines))
        self.assertEqual((out.engine, out.text), ("indra", "ТИЛХАТ\n\nМен 45 000 000 сўм\nқарз олдим."))
        self.assertEqual(out.boxes[0]["bbox"], [0.1, 0.05, 0.9, 0.1])

    def test_tesseract_reads_when_indra_breaks_or_finds_nothing(self) -> None:
        def broken(_image):
            raise RuntimeError("model")

        for page in (broken, lambda _image: SimpleNamespace(lines=[])):
            self.assertEqual(self._read(page).engine, "tesseract")

    def test_case_documents_never_go_to_the_cloud(self) -> None:
        for provider in ("gemini", "auto", "indra", "tesseract"):
            settings = SimpleNamespace(ocr_provider=provider, gemini_api_key="key", ocr_gemini_model="m")
            with patch.object(ocr, "_settings", settings), patch.object(ocr, "_build_backend", side_effect=lambda _lang, cfg: cfg["ocr_provider"]):
                self.assertIn(OcrEngine()._current_backend("uzb", local_only=True), ("indra", "tesseract"))

    @unittest.skipUnless((ocr._INDRA_MODEL / "rec.onnx").exists(), "run scripts/get_ocr_model.py")
    def test_the_real_model_reads_a_page(self) -> None:
        with tempfile.TemporaryDirectory() as folder:
            photo = Path(folder) / "scan.jpg"
            photo.write_bytes(_text_image("JPEG"))
            out = _IndraBackend("eng").run(str(photo))
        self.assertIn("DEBT CONTRACT REVIEW", out.text)
        self.assertIn("1500000", out.text)

