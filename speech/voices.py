"""Tells who said what.

Two models help each other. CAM++ says how alike two phrases sound anywhere in
the recording; the listener says, for phrases close to each other, whether the
voice changed. Alone, the first joins people who share one microphone and the
second forgets everybody after ten seconds.
"""
from __future__ import annotations

from pathlib import Path

import numpy as np
import sherpa_onnx

from listening import Window, fewest_people

RATE = 16_000
PAUSE = 0.35  # a shorter silence is one person taking a breath
LONGEST = 8.0  # one person can talk on without a pause; seconds per comparison
CLEAR = 1.0  # shorter phrases ("ha", "yo'q") are too little to define a voice
SAME_VOICE = 0.3  # average likeness below this means different people
NEARBY = 0.15  # what the listener's opinion adds to the likeness or takes from it


def turns(words: list[dict], changes: set[int] = frozenset()) -> list[list[int]]:
    """Runs of word numbers that one person most likely said."""
    result: list[list[int]] = []
    for i, word in enumerate(words):
        run = result[-1] if result else None
        if (
            run
            and i not in changes
            and word["start"] - words[run[-1]]["end"] < PAUSE
            and not words[run[-1]]["text"].endswith((".", "?", "!", "…"))
            and word["end"] - words[run[0]]["start"] <= LONGEST
        ):
            run.append(i)
        else:
            result.append([i])
    return result


def heard_in(windows: list[Window], words: list[dict]) -> list[dict[int, int]]:
    """For every window, which of its voices said each word."""
    starts = np.array([word["start"] for word in words])
    result = []
    for window in windows:
        voices = {}
        first = int(np.searchsorted(starts, window.start))
        for i in range(first, len(words)):
            begin = int((words[i]["start"] - window.start) * window.rate)
            end = int((words[i]["end"] - window.start) * window.rate) + 1
            if end > len(window.voices):
                break
            time = window.voices[begin:end].sum(0)
            if time.any():
                voices[i] = int(time.argmax())
        result.append(voices)
    return result


def changes_of_voice(heard: list[dict[int, int]], count: int) -> set[int]:
    """Words where, by most windows, another voice takes over from the word before."""
    changed, seen = np.zeros(count), np.zeros(count)
    for voices in heard:
        for i in voices:
            if i - 1 in voices:
                seen[i] += 1
                changed[i] += voices[i] != voices[i - 1]
    return {int(i) for i in np.flatnonzero(changed > seen / 2)}


def closeness(heard: list[dict[int, int]], runs: list[list[int]]) -> np.ndarray:
    """-1 to 1 for runs heard in the same windows: different voices or the same; 0 if never."""
    owner = {word: number for number, run in enumerate(runs) for word in run}
    agree, seen = np.zeros((len(runs), len(runs))), np.zeros((len(runs), len(runs)))
    for voices in heard:
        said: dict[int, list[int]] = {}
        for word, voice in voices.items():
            said.setdefault(owner[word], []).append(voice)
        numbers = list(said)
        main = np.array([np.bincount(said[n]).argmax() for n in numbers])
        if numbers:
            grid = np.ix_(numbers, numbers)
            agree[grid] += np.where(main[:, None] == main[None, :], 1, -1)
            seen[grid] += 1
    return agree / np.maximum(seen, 1)


def group(likeness: np.ndarray, seconds: np.ndarray, people: int | None, fewest: int = 1) -> np.ndarray:
    """A person's number for every run, joining the most alike first."""
    clear = np.flatnonzero(seconds >= CLEAR)
    if not len(clear):
        clear = np.arange(len(seconds))
    members = {i: [int(run)] for i, run in enumerate(clear)}
    table = likeness[np.ix_(clear, clear)].copy()
    np.fill_diagonal(table, -9)
    while len(members) > (people or fewest):
        a, b = np.unravel_index(table.argmax(), table.shape)
        if not people and table[a, b] < SAME_VOICE:
            break
        size_a, size_b = len(members[a]), len(members[b])
        merged = (size_a * table[a] + size_b * table[b]) / (size_a + size_b)
        table[a] = table[:, a] = merged
        table[a, a] = -9
        table[b] = table[:, b] = -9
        members[a] += members.pop(b)
    # Every run, the short ones too, goes to the person it resembles most.
    persons = list(members.values())
    nearest = np.stack([likeness[:, p] @ seconds[p] / seconds[p].sum() for p in persons], 1).argmax(1)
    for number, runs in enumerate(persons):
        nearest[runs] = number
    return nearest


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

    def name(
        self, samples: bytes, words: list[dict], windows: list[Window], people: int | None = None
    ) -> list[dict]:
        """The same words with ``speaker``: 1 for whoever spoke first, then 2, 3..."""
        if not words:
            return []
        heard = heard_in(windows, words)
        runs = turns(words, changes_of_voice(heard, len(words)))
        audio = np.frombuffer(samples, np.float32)
        ends = [(words[run[0]]["start"], words[run[-1]]["end"]) for run in runs]
        voices = np.stack([self._voice(audio, start, end) for start, end in ends])
        seconds = np.array([max(end - start, 0.05) for start, end in ends])
        likeness = voices @ voices.T + NEARBY * closeness(heard, runs)
        numbers: dict[int, int] = {}
        return [
            {**words[i], "speaker": numbers.setdefault(int(person), len(numbers) + 1)}
            for run, person in zip(runs, group(likeness, seconds, people, fewest_people(windows)))
            for i in run
        ]
