"""Runs TinyASR (Telegram's on-device speech models) on a recorded file."""
from __future__ import annotations

import ctypes
import json
import subprocess
import threading
from pathlib import Path

RATE = 16_000
_CHUNK = RATE * 30


class SpeechError(RuntimeError):
    """The audio could not be read or recognised."""


def decode(path: str) -> bytes:
    """Any audio or video file as 16 kHz mono float32 samples."""
    run = subprocess.run(
        ["ffmpeg", "-nostdin", "-v", "error", "-i", path, "-vn", "-ac", "1", "-ar", str(RATE), "-f", "f32le", "-"],
        capture_output=True,
    )
    if run.returncode or not run.stdout:
        raise SpeechError("audio_unreadable")
    return run.stdout


class Engine:
    """The library plus every model found in ``home/models``."""

    def __init__(self, home: Path, threads: int = 4) -> None:
        library = next(home.glob("libtinyasr.*"), None)
        if library is None:
            raise SpeechError("engine_missing: run speech/setup.sh")
        lib = ctypes.CDLL(str(library))
        text, handle, size = ctypes.c_char_p, ctypes.c_void_p, ctypes.c_size_t
        floats = ctypes.POINTER(ctypes.c_float)
        for name, result, *arguments in (
            ("load_file", handle, text, text, text, size),
            ("set_threads", None, handle, ctypes.c_uint32),
            ("lang_count", ctypes.c_uint32, handle),
            ("lang", text, handle, ctypes.c_uint32),
            ("file_new", handle, handle, text, ctypes.c_uint32, text, size),
            ("file_push", None, handle, floats, size),
            ("file_finish", None, handle),
            ("file_next", text, handle),
            ("file_free", None, handle),
        ):
            function = getattr(lib, f"tinyasr_{name}")
            function.restype, function.argtypes = result, arguments
        self._lib = lib
        self._lock = threading.Lock()  # one recording at a time: it already uses every fast core
        self._models: dict[str, int] = {}
        vad = str(home / "models/silero_vad.onnx").encode()
        for model in sorted((home / "models").glob("*.tzf")):
            error = ctypes.create_string_buffer(512)
            loaded = lib.tinyasr_load_file(str(model).encode(), vad, error, len(error))
            if not loaded:
                raise SpeechError(f"{model.name}: {error.value.decode()}")
            lib.tinyasr_set_threads(loaded, threads)
            for i in range(lib.tinyasr_lang_count(loaded)):
                self._models[lib.tinyasr_lang(loaded, i).decode()] = loaded

    @property
    def languages(self) -> list[str]:
        return list(self._models)

    def transcribe(self, samples: bytes, language: str) -> list[dict]:
        """Words as ``{"text", "start", "end"}``, times in seconds."""
        lib, error = self._lib, ctypes.create_string_buffer(512)
        total = len(samples) // 4
        audio = (ctypes.c_float * total).from_buffer_copy(samples, 0)
        with self._lock:
            job = lib.tinyasr_file_new(self._models[language], language.encode(), 0, error, len(error))
            if not job:
                raise SpeechError(error.value.decode())
            try:
                words: list[dict] = []
                for start in range(0, total, _CHUNK):
                    part = ctypes.cast(ctypes.byref(audio, start * 4), ctypes.POINTER(ctypes.c_float))
                    lib.tinyasr_file_push(job, part, min(_CHUNK, total - start))
                    self._drain(job, words)
                lib.tinyasr_file_finish(job)
                self._drain(job, words)
                return words
            finally:
                lib.tinyasr_file_free(job)

    def _drain(self, job: int, words: list[dict]) -> None:
        while (ready := self._lib.tinyasr_file_next(job)) is not None:
            words.extend(json.loads(ready))
