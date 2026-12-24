"""Tells who said what: compares the voices of the phrases TinyASR found."""
from __future__ import annotations

from pathlib import Path

import numpy as np
import sherpa_onnx

RATE = 16_000
PAUSE = 0.35  # a shorter silence is one person taking a breath
LONGEST = 8.0  # one person can talk on without a pause; seconds per comparison
CLEAR = 1.0  # shorter phrases ("ha", "yo'q") are too little to define a voice
SAME_VOICE = 0.35  # average likeness below this means different people


def turns(words: list[dict]) -> list[list[dict]]:
    """Runs of words that one person most likely said."""
    result: list[list[dict]] = []
    for word in words:
        last = result[-1] if result else None
        if (
            last
            and word["start"] - last[-1]["end"] < PAUSE
            and not last[-1]["text"].endswith((".", "?", "!", "…"))
            and word["end"] - last[0]["start"] <= LONGEST
        ):
            last.append(word)
        else:
            result.append([word])
    return result


def group(voices: np.ndarray, seconds: np.ndarray, people: int | None) -> np.ndarray:
    """A person's number for every voice (unit vectors), merging the closest first."""
    clear = np.flatnonzero(seconds >= CLEAR)
    if not len(clear):
        clear = np.arange(len(voices))
    members = {i: [int(v)] for i, v in enumerate(clear)}
    likeness = voices[clear] @ voices[clear].T
    np.fill_diagonal(likeness, -2)
    while len(members) > 1:
        a, b = np.unravel_index(likeness.argmax(), likeness.shape)
        if len(members) <= people if people else likeness[a, b] < SAME_VOICE:
            break
        size_a, size_b = len(members[a]), len(members[b])
        merged = (size_a * likeness[a] + size_b * likeness[b]) / (size_a + size_b)
        likeness[a] = likeness[:, a] = merged
        likeness[a, a] = -2
        likeness[b] = likeness[:, b] = -2
        members[a] += members.pop(b)
    # Every phrase, the short ones too, goes to the person it resembles most.
    people_voices = np.stack([(voices[m] * seconds[m, None]).sum(0) for m in members.values()])
    people_voices /= np.linalg.norm(people_voices, axis=1, keepdims=True)
    return (voices @ people_voices.T).argmax(1)


class Voices:
    def __init__(self, model: Path, threads: int = 4) -> None:
        self._model = sherpa_onnx.SpeakerEmbeddingExtractor(
            sherpa_onnx.SpeakerEmbeddingExtractorConfig(model=str(model), num_threads=threads)
        )

    def _voice(self, audio: np.ndarray, start: float, end: float) -> np.ndarray:
        start, end = start - 0.1, end + 0.1
        if end - start < 0.6:
            start, end = (start + end) / 2 - 0.3, (start + end) / 2 + 0.3
        stream = self._model.create_stream()
        stream.accept_waveform(RATE, audio[max(0, int(start * RATE)) : int(end * RATE)])
        stream.input_finished()
        voice = np.array(self._model.compute(stream))
        return voice / np.linalg.norm(voice)

    def name(self, samples: bytes, words: list[dict], people: int | None = None) -> list[dict]:
        """The same words with ``speaker``: 1 for whoever spoke first, then 2, 3..."""
        runs = turns(words)
        if not runs:
            return []
        audio = np.frombuffer(samples, np.float32)
        voices = np.stack([self._voice(audio, run[0]["start"], run[-1]["end"]) for run in runs])
        seconds = np.array([run[-1]["end"] - run[0]["start"] for run in runs])
        numbers: dict[int, int] = {}
        return [
            {**word, "speaker": numbers.setdefault(int(person), len(numbers) + 1)}
            for run, person in zip(runs, group(voices, seconds, people))
            for word in run
        ]
