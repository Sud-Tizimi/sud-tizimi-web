"""OCR engine — Indra / Tesseract / PaddleOCR / Gemini / Stub.

``OCR_PROVIDER`` names the backend:

    indra      (local; reads scans and photos best; scripts/get_ocr_model.py)
    tesseract  (local; also the spare when Indra cannot start or finds nothing)
    paddle     (local; heavy install)
    gemini     (cloud; needs ``GEMINI_API_KEY``; never used for case documents)

With none of them a stub refuses the job instead of returning an empty page.

The backend is selected once, lazily, on first use. Output is normalised to a
single shape regardless of backend:

    {"text": str, "boxes": [{"text","bbox":[x1,y1,x2,y2],"confidence"}], "confidence": float}

Boxes are normalised 0..1 so they map onto any rendering of the same image.
"""
from __future__ import annotations

import logging
import os
import threading
from dataclasses import dataclass, field
from functools import lru_cache
from pathlib import Path

from app.config import get_settings
from app.services.ocr.preprocess import preprocess_image

_log = logging.getLogger(__name__)

# Cached settings proxy — engine is long-lived; _settings.ocr_provider can
# change at runtime via the admin/runtime layer.
_settings = get_settings()


class OcrUnavailable(RuntimeError):
    """No engine on this computer reads the language asked for."""


@dataclass
class OcrOutput:
    text: str = ""
    boxes: list[dict] = field(default_factory=list)
    confidence: float = 0.0
    engine: str = "stub"
    lang: str | None = None

    def to_dict(self) -> dict:
        return {
            "text": self.text,
            "boxes": self.boxes,
            "confidence": self.confidence,
            "engine": self.engine,
            "lang": self.lang,
        }


class _PaddleBackend:
    name = "paddleocr"

    def __init__(self, lang: str) -> None:
        from paddleocr import PaddleOCR  # type: ignore

        self.lang = lang
        self._ocr = PaddleOCR(use_angle_cls=True, lang=lang, show_log=False)

    def run(self, image_path: str) -> OcrOutput:
        raw = self._ocr.ocr(image_path, cls=True)
        boxes: list[dict] = []
        texts: list[str] = []
        confs: list[float] = []
        for page in raw or []:
            for line in page or []:
                box, (text, conf) = line[0], line[1]
                xs = [p[0] for p in box]
                ys = [p[1] for p in box]
                bbox = [min(xs), min(ys), max(xs), max(ys)]
                if conf >= _settings.ocr_min_confidence:
                    boxes.append({"text": text, "bbox": bbox, "confidence": float(conf)})
                    texts.append(text)
                    confs.append(float(conf))
        return OcrOutput(
            text="\n".join(texts),
            boxes=boxes,
            confidence=(sum(confs) / len(confs)) if confs else 0.0,
            engine=self.name,
            lang=self.lang,
        )


_TESSERACT_PATHS = (
    r"C:\Program Files\Tesseract-OCR\tesseract.exe",
    r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
    "/usr/bin/tesseract",
    "/opt/homebrew/bin/tesseract",
    "/usr/local/bin/tesseract",
)
_TESS_LANG_MAP = {"en": "eng", "ru": "rus", "uz": "uzb", "ch": "chi_sim"}


def _resolve_tess_lang(lang: str) -> str:
    """Allow 'uzb+rus+eng' (pass-through) or short codes like 'en' -> 'eng'."""
    if "+" in lang or len(lang) > 3:
        return lang
    return _TESS_LANG_MAP.get(lang, lang)


class _TesseractBackend:
    name = "tesseract"

    def __init__(self, lang: str) -> None:
        import pytesseract  # type: ignore

        cmd = _settings.tesseract_cmd
        if not cmd:
            cmd = next((p for p in _TESSERACT_PATHS if os.path.exists(p)), None)
        if cmd:
            pytesseract.pytesseract.tesseract_cmd = cmd

        if _settings.tessdata_dir:
            os.environ["TESSDATA_PREFIX"] = _settings.tessdata_dir

        pytesseract.get_tesseract_version()

        wanted = _resolve_tess_lang(lang)
        self.lang = self._installed_langs(pytesseract, wanted)
        # Read with what there is, but say so: Cyrillic read as English is gibberish.
        self.complete = self.lang == wanted
        self._pt = pytesseract
        self._config = ""

    @staticmethod
    def _installed_langs(pytesseract, lang: str) -> str:
        """Drop languages without a traineddata pack.

        Tesseract refuses the whole request when one pack is missing, so
        "uzb+rus+eng" on an English-only install would read nothing at all.
        """
        installed = set(pytesseract.get_languages())
        wanted = lang.split("+")
        usable = [code for code in wanted if code in installed]
        if len(usable) < len(wanted):
            _log.warning(
                "Tesseract language packs missing: %s (install tesseract-lang)",
                "+".join(code for code in wanted if code not in installed),
            )
        if not usable:
            raise RuntimeError(f"no tesseract language pack for {lang}")
        return "+".join(usable)

    def run(self, image_path: str) -> OcrOutput:
        """Run several OCR variants and keep the best.

        Printed text reads best from the original image (PSM 3); handwriting and
        faint scans read better from an Otsu-binarised, upscaled image (PSM 6).
        We try both and pick whichever recognises more text with high confidence,
        so each image automatically gets the treatment that suits it.
        """
        from PIL import Image  # type: ignore

        base = Image.open(image_path)
        candidates: list[tuple] = [(base, 3)]
        binarized = self._binarize(image_path)
        if binarized is not None:
            candidates.append((binarized, 6))
        handwriting = self._enhance_handwriting(image_path)
        if handwriting is not None:
            candidates.append((handwriting, 11))

        best: OcrOutput | None = None
        best_score = -1.0
        for img, psm in candidates:
            out = self._ocr_image(img, psm)
            score = sum(b["confidence"] for b in out.boxes)
            if score > best_score:
                best_score, best = score, out
        return best or OcrOutput(engine=self.name, lang=self.lang)

    def _ocr_image(self, img, psm: int) -> OcrOutput:
        iw, ih = img.size
        iw = max(iw, 1)
        ih = max(ih, 1)
        data = self._pt.image_to_data(
            img, lang=self.lang, config=f"--psm {psm}",
            output_type=self._pt.Output.DICT,
        )
        boxes: list[dict] = []
        lines: dict[tuple, list[str]] = {}
        confs: list[float] = []
        n = len(data.get("text", []))
        for i in range(n):
            text = (data["text"][i] or "").strip()
            conf = float(data["conf"][i]) / 100.0 if data["conf"][i] not in ("-1", -1) else 0.0
            if text and conf >= _settings.ocr_min_confidence:
                x, y, w, h = data["left"][i], data["top"][i], data["width"][i], data["height"][i]
                boxes.append({
                    "text": text,
                    "bbox": [round(x / iw, 4), round(y / ih, 4),
                             round((x + w) / iw, 4), round((y + h) / ih, 4)],
                    "confidence": round(conf, 4),
                })
                # Sparse mode calls every line a block of its own.
                paragraph = (0, 0) if psm == 11 else (data["block_num"][i], data["par_num"][i])
                line = (paragraph, data["block_num"][i], data["par_num"][i], data["line_num"][i])
                lines.setdefault(line, []).append(text)
                confs.append(conf)
        read, previous = "", None
        for (paragraph, *_), words in lines.items():
            if read:
                read += "\n" if paragraph == previous else "\n\n"
            read += " ".join(words)
            previous = paragraph
        return OcrOutput(
            text=read,
            boxes=boxes,
            confidence=(sum(confs) / len(confs)) if confs else 0.0,
            engine=self.name,
            lang=self.lang,
        )

    @staticmethod
    def _binarize(image_path: str):
        try:
            import cv2  # type: ignore
            from PIL import Image  # type: ignore

            img = cv2.imread(image_path)
            if img is None:
                return None
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            h, w = gray.shape[:2]
            longest = max(h, w)
            if longest < 1900:
                s = 1900 / max(longest, 1)
                gray = cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
            _, th = cv2.threshold(gray, 0, 255, cv2.THRESH_BINARY + cv2.THRESH_OTSU)
            return Image.fromarray(th)
        except Exception:  # pragma: no cover
            return None

    @staticmethod
    def _enhance_handwriting(image_path: str):
        try:
            import cv2  # type: ignore
            import numpy as np  # type: ignore
            from PIL import Image  # type: ignore

            img = cv2.imread(image_path)
            if img is None:
                return None
            gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
            longest = max(gray.shape[:2])
            if longest < 2200:
                s = 2200 / max(longest, 1)
                gray = cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_CUBIC)
            gray = cv2.fastNlMeansDenoising(gray, h=7)
            sharp = cv2.filter2D(gray, -1, np.array([[0, -1, 0], [-1, 5, -1], [0, -1, 0]]))
            return Image.fromarray(sharp)
        except Exception:  # pragma: no cover
            return None


class _GeminiBackend:
    """Google AI Studio (Gemini) OCR — best for handwriting. Per-word boxes."""

    name = "gemini"
    wants_preprocess = False

    def __init__(self, lang: str, cfg: dict) -> None:
        from app.services.ocr import gemini as _g

        if not _g.is_configured(cfg):
            raise RuntimeError("Gemini not configured")
        self.lang = lang
        self._g = _g
        self._key = cfg["gemini_api_key"]
        self._model = cfg["gemini_model"]

    def run(self, image_path: str) -> OcrOutput:
        out = self._g.recognize(image_path, api_key=self._key, model=self._model, lang=self.lang)
        return OcrOutput(
            text=out["text"],
            boxes=out["boxes"],
            confidence=out["confidence"],
            engine=out["engine"],
            lang=out["lang"],
        )


_INDRA_MODEL = Path(__file__).parents[3] / "models/indra"
# Letters of other alphabets that Indra sometimes sees in "сўм"; Uzbek and Russian have none of them.
_INDRA_LETTERS = str.maketrans("ӱӯүұӳӰӮҮҰӲ", "ўўўўўЎЎЎЎЎ")


@lru_cache(maxsize=1)
def _indra():
    """One model for every language; it tells the alphabets apart by itself."""
    if not (_INDRA_MODEL / "rec.onnx").exists():
        raise RuntimeError("no Indra model, run scripts/get_ocr_model.py")
    import indra_ocr  # type: ignore

    # With a folder given nothing is ever downloaded.
    return indra_ocr.load(_INDRA_MODEL, threads=4, math=False), threading.Lock()


class _IndraBackend:
    name = "indra"
    wants_preprocess = False

    def __init__(self, lang: str) -> None:
        self.lang = lang
        self._model, self._lock = _indra()

    def run(self, image_path: str) -> OcrOutput:
        import cv2  # type: ignore

        image = cv2.imread(image_path, cv2.IMREAD_GRAYSCALE)  # turns a phone photo upright too
        if image is None:
            raise RuntimeError("unreadable image")
        with self._lock:
            page = self._model.ocr(image)
        height, width = image.shape[:2]
        text, boxes, below = "", [], None
        for line in page.lines:
            words = line.text.strip().translate(_INDRA_LETTERS)
            if not words or line.conf < _settings.ocr_min_confidence:
                continue
            x1, y1, x2, y2 = line.box
            if text:
                text += "\n\n" if y1 - below > y2 - y1 else "\n"
            text, below = text + words, y2
            boxes.append({
                "text": words,
                "bbox": [round(x1 / width, 4), round(y1 / height, 4), round(x2 / width, 4), round(y2 / height, 4)],
                "confidence": round(float(line.conf), 4),
            })
        confidence = sum(box["confidence"] for box in boxes) / len(boxes) if boxes else 0.0
        return OcrOutput(text=text, boxes=boxes, confidence=confidence, engine=self.name, lang=self.lang)


class _StubBackend:
    name = "stub"

    def __init__(self, lang: str) -> None:
        self.lang = lang

    def run(self, image_path: str) -> OcrOutput:
        _log.warning(
            "No OCR backend installed — returning stub. "
            "Run scripts/get_ocr_model.py for Indra or install Tesseract."
        )
        return OcrOutput(text="", boxes=[], confidence=0.0, engine=self.name, lang=self.lang)


def _build_backend(lang: str, cfg: dict):
    """Pick the OCR backend: Gemini if configured, else local engines."""
    if cfg.get("ocr_provider") == "gemini" and cfg.get("gemini_api_key"):
        try:
            backend = _GeminiBackend(lang, cfg)
            _log.info("OCR backend: gemini (model=%s)", cfg.get("gemini_model"))
            return backend
        except Exception as exc:
            _log.warning("Gemini backend unavailable, falling back to local: %s", exc)
    # Honour an explicit local provider.  This matters to callers that need a
    # deterministic, offline-only OCR path (the document-analysis pipeline).
    builders = {
        "tesseract": (_TesseractBackend,),
        "indra": (_IndraBackend, _TesseractBackend),
    }.get(cfg.get("ocr_provider"), (_PaddleBackend, _IndraBackend, _TesseractBackend))
    for builder in builders:
        try:
            backend = builder(lang)
            _log.info("OCR backend: %s (lang=%s)", backend.name, lang)
            return backend
        except Exception as exc:
            _log.warning("OCR backend %s unavailable: %s", builder.name, exc)
    _log.info("OCR backend: stub (no real engine installed)")
    return _StubBackend(lang)


class OcrEngine:
    """Public OCR facade."""

    def __init__(self) -> None:
        self._backends: dict[tuple[str, bool], object] = {}

    def _current_backend(self, lang: str, *, local_only: bool = False):
        provider = _settings.ocr_provider
        # Document extraction must never send judicial documents to a cloud
        # provider, whatever the global OCR configuration says.
        if local_only:
            effective = "tesseract" if provider == "tesseract" else "indra"
        # "auto" — use Gemini only if its key is configured
        elif provider == "auto":
            effective = "gemini" if _settings.gemini_api_key else "indra"
        else:
            effective = provider
        cfg = {
            "ocr_provider": effective,
            "gemini_api_key": _settings.gemini_api_key,
            "gemini_model": _settings.ocr_gemini_model,
        }
        cache_key = (lang, local_only)
        if cache_key not in self._backends:
            self._backends[cache_key] = _build_backend(lang, cfg)
        return self._backends[cache_key]

    def recognize(
        self,
        image_path: str | Path,
        *,
        lang: str | None = None,
        preprocess: bool = True,
        local_only: bool = False,
    ) -> OcrOutput:
        """Recognise text in a single image."""
        lang = lang or _settings.ocr_lang
        backend = self._current_backend(lang, local_only=local_only)
        if isinstance(backend, _StubBackend):
            # An empty page would look like an empty document.
            raise OcrUnavailable(lang)
        if isinstance(backend, _IndraBackend):
            try:
                if (out := backend.run(str(image_path))).text:
                    return out
            except Exception as exc:  # noqa: BLE001 — the spare engine takes over
                _log.warning("Indra failed, reading with Tesseract: %s", exc)
            try:
                backend = _TesseractBackend(lang)
            except Exception:  # noqa: BLE001 — no spare here, so the page has no text
                return OcrOutput(engine="indra", lang=lang)
        path = original = str(image_path)
        if preprocess and getattr(backend, "wants_preprocess", True):
            path = preprocess_image(path)
        try:
            return backend.run(path)
        except Exception as exc:  # pragma: no cover
            _log.error("OCR run failed on %s: %s", path, exc)
            return OcrOutput(engine=getattr(backend, "name", "stub"), lang=lang)
        finally:
            if path != original:  # a readable copy of somebody's document
                Path(path).unlink(missing_ok=True)

    @property
    def is_real(self) -> bool:
        """True if a real (non-stub) backend reads every default language."""
        backend = self._current_backend(_settings.ocr_lang)
        return not isinstance(backend, _StubBackend) and getattr(backend, "complete", True)

    @property
    def active_engine(self) -> str:
        return getattr(self._current_backend(_settings.ocr_lang), "name", "stub")


ocr_engine = OcrEngine()
