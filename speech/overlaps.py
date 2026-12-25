"""Finds where people talk at the same time.

The recogniser writes one voice down there and drops the other, and the text
still looks clean. These places have to be shown to whoever signs the record.
"""
from __future__ import annotations

import numpy as np

from listening import Window

SURE = 0.25
SHORTEST = 0.15  # seconds
NEAR = 0.3


def find(windows: list[Window], length: float) -> list[tuple[float, float]]:
    """``(start, end)`` of every such place in ``length`` seconds of audio."""
    if not windows:
        return []
    rate, frames = windows[0].rate, len(windows[0].together)
    total = np.zeros(int(windows[-1].start * rate) + frames + 1)
    votes = np.zeros_like(total)
    for window in windows:
        at = int(window.start * rate)
        total[at : at + frames] += window.together
        votes[at : at + frames] += 1
    heard = (total / np.maximum(votes, 1))[: int(length * rate)] > SURE
    edges = np.flatnonzero(np.diff(np.r_[0, heard.astype(int), 0]))
    spans = [(float(a / rate), float(b / rate)) for a, b in zip(edges[::2], edges[1::2])]
    return [(a, b) for a, b in spans if b - a >= SHORTEST]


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
