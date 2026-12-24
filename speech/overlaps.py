"""Finds where people talk at the same time.

The recogniser writes one voice down there and drops the other, and the text
still looks clean. These places have to be shown to whoever signs the record.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import onnxruntime

RATE = 16_000
WINDOW = 10 * RATE  # what the model takes
STEP = WINDOW // 4  # every moment is judged up to four times
TWO_VOICES = 4  # its classes 4-6 are pairs of people, 0-3 silence or one person
SURE = 0.25
SHORTEST = 0.15  # seconds
NEAR = 0.3


class Overlaps:
    def __init__(self, model: Path, threads: int = 4) -> None:
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = threads
        self._model = onnxruntime.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
        self._input = self._model.get_inputs()[0].name

    def find(self, samples: bytes) -> list[tuple[float, float]]:
        """``(start, end)`` in seconds of every such place."""
        audio = np.frombuffer(samples, np.float32)
        total = votes = None
        for start in range(0, max(len(audio) - WINDOW + STEP, 1), STEP):
            window = np.zeros((1, 1, WINDOW), np.float32)
            piece = audio[start : start + WINDOW]
            window[0, 0, : len(piece)] = piece
            scores = self._model.run(None, {self._input: window})[0][0]
            chances = np.exp(scores - scores.max(1, keepdims=True))
            together = chances[:, TWO_VOICES:].sum(1) / chances.sum(1)
            if total is None:
                frames = len(together)
                total = np.zeros(int(len(audio) / WINDOW * frames) + 2 * frames)
                votes = np.zeros_like(total)
            at = int(start / WINDOW * frames)
            total[at : at + frames] += together
            votes[at : at + frames] += 1
        second = frames * RATE / WINDOW
        heard = (total / np.maximum(votes, 1))[: int(len(audio) / RATE * second)] > SURE
        edges = np.flatnonzero(np.diff(np.r_[0, heard.astype(int), 0]))
        spans = [(a / second, b / second) for a, b in zip(edges[::2], edges[1::2])]
        return [(float(a), float(b)) for a, b in spans if b - a >= SHORTEST]


def mark(phrases: list[dict], spans: list[tuple[float, float]]) -> list[dict]:
    """Adds ``overlap``: to words, whether it covers them; to phrases, when it starts."""
    for phrase in phrases:
        phrase["overlap"] = None
        for word in phrase["words"]:
            word["overlap"] = any(start < word["end"] and word["start"] < end for start, end in spans)
    for start, end in spans:
        touched = [p for p in phrases if p["start"] - NEAR < end and start < p["end"] + NEAR]
        if not touched and phrases:  # only the lost voice was there
            touched = [min(phrases, key=lambda p: min(abs(p["start"] - end), abs(p["end"] - start)))]
        for phrase in touched:
            if phrase["overlap"] is None:
                phrase["overlap"] = start
    return phrases
