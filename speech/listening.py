"""Hears how many voices sound at every moment and where one takes over from another.

The model (pyannote segmentation 3.0) listens to ten seconds at a time. Inside
such a window it tells up to three voices apart very well, but it does not know
who they are: voice 1 of one window may be voice 3 of the next.
"""
from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

import numpy as np
import onnxruntime

RATE = 16_000
SECONDS = 10
WINDOW = SECONDS * RATE
STEP = WINDOW // 4  # every moment is heard up to four times
# The model's seven answers as sets of voices: nobody, one of three, a pair.
SETS = np.array([[0, 0, 0], [1, 0, 0], [0, 1, 0], [0, 0, 1], [1, 1, 0], [1, 0, 1], [0, 1, 1]], bool)


@dataclass(frozen=True)
class Window:
    start: float  # seconds
    voices: np.ndarray  # frames x 3, who speaks
    together: np.ndarray  # frames, how likely two people speak at once

    @property
    def rate(self) -> float:
        """Frames in a second."""
        return len(self.voices) / SECONDS


class Listener:
    def __init__(self, model: Path, threads: int = 4) -> None:
        options = onnxruntime.SessionOptions()
        options.intra_op_num_threads = threads
        self._model = onnxruntime.InferenceSession(str(model), options, providers=["CPUExecutionProvider"])
        self._input = self._model.get_inputs()[0].name

    def hear(self, samples: bytes) -> list[Window]:
        audio = np.frombuffer(samples, np.float32)
        windows = []
        for start in range(0, max(len(audio) - WINDOW + STEP, 1), STEP):
            sound = np.zeros((1, 1, WINDOW), np.float32)
            piece = audio[start : start + WINDOW]
            sound[0, 0, : len(piece)] = piece
            scores = self._model.run(None, {self._input: sound})[0][0]
            chances = np.exp(scores - scores.max(1, keepdims=True))
            chances /= chances.sum(1, keepdims=True)
            voices = SETS[scores.argmax(1)]
            voices[int(np.ceil(len(voices) * len(piece) / WINDOW)) :] = False
            windows.append(Window(start / RATE, voices, chances[:, 4:].sum(1)))
        return windows


def fewest_people(windows: list[Window]) -> int:
    """How many different people there are at the very least.

    Two voices in one window are two people however alike they sound. One odd
    window proves nothing, so it has to happen again.
    """
    counts = []
    for window in windows:
        alone = window.voices & (window.voices.sum(1, keepdims=True) == 1)
        counts.append(int((alone.sum(0) / window.rate >= 1).sum()))
    counts = np.array([count for count in counts if count])
    for people in (3, 2):
        times = int((counts >= people).sum())
        if times >= min(2, max(len(counts), 1)) and times >= 0.15 * len(counts):
            return people
    return 1
