"""Local speech server: the API that ``LOCAL_ASR_BASE_URL`` expects, on TinyASR.

Start it with ``speech/run.sh``. Audio never leaves this computer.
"""
from __future__ import annotations

import tempfile
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, UploadFile
from fastapi.concurrency import run_in_threadpool

from engine import Engine, SpeechError, decode
from overlaps import Overlaps, mark
from phrases import phrases, spelling
from voices import Voices

# What the app calls a language -> what the model calls it. Courtroom Uzbek is
# full of Russian phrases; the mixed mode writes each in its own alphabet.
LANGUAGES = {
    "Uzbek": "uz-Latin-Russian",
    "UzbekCyrillic": "uz-Cyrl",
    "Russian": "ru",
    "English": "en",
}

app = FastAPI(title="Faysal AI speech")
HOME = Path(__file__).parent / "engine"
engine = Engine(HOME)
voices = Voices(HOME / "voice.onnx")
overlaps = Overlaps(HOME / "overlap.onnx")


@app.get("/health")
def health() -> dict:
    return {"status": "ok", "model": "tinyasr"}


@app.get("/languages")
def languages() -> dict:
    return {"languages": [name for name, code in LANGUAGES.items() if code in engine.languages]}


@app.post("/transcribe")
async def transcribe(
    file: UploadFile = File(...),
    language: str = Form("Uzbek"),
    diarize: bool = Form(False),
    speakers: int | None = Form(None, ge=1, le=20),
) -> dict:
    code = LANGUAGES.get(language)
    if code not in engine.languages:
        raise HTTPException(400, "unsupported_language")
    with tempfile.NamedTemporaryFile(suffix=Path(file.filename or "").suffix) as audio:
        audio.write(await file.read())
        audio.flush()
        try:
            samples = await run_in_threadpool(decode, audio.name)
            words = await run_in_threadpool(engine.transcribe, samples, code)
            words = [word for word in words if word["text"].strip()]  # without paragraph marks
            if diarize:
                words = await run_in_threadpool(voices.name, samples, words, speakers)
                spans = await run_in_threadpool(overlaps.find, samples)
        except SpeechError as error:
            raise HTTPException(422, str(error)) from error
    if code.startswith("uz"):
        words = [{**word, "text": spelling(word["text"])} for word in words]
    segments = phrases(words)
    if diarize:
        mark(segments, spans)
    return {
        "model": "tinyasr",
        "language": language,
        "duration": len(samples) / 4 / 16_000,
        "text": "\n".join(segment["text"] for segment in segments),
        "segments": segments,
    }
