"""Who says what in the documents of a case.

A claim is the claimant's word, a contract is written evidence, and a hearing
record holds the words of everyone who spoke. Without this difference "the debt
was not returned" and "I returned it" are just two sentences.
"""
from __future__ import annotations

import re
import textwrap
from collections import Counter
from collections.abc import Sequence
from dataclasses import dataclass, replace

from app.api.schemas.ai_analysis import AICaseDocumentInput, CaseRole
from app.services.ai_law.uzbek import normalize

# "Javobgar   02:44", as the hearing page writes it, with its note about overlapping speech.
_TURN = re.compile(r"^(?P<speaker>\S.{0,70}?)\s{2,}(?P<time>\d{1,2}:\d{2}(?::\d{2})?)(?P<note>\s+\(.*\))?\s*$")
_ROLES: tuple[tuple[CaseRole, tuple[str, ...]], ...] = (
    ("claimant", ("da'vogar", "arizachi", "истец", "истц", "заявитель")),
    ("respondent", ("javobgar", "ответчик", "sudlanuvchi", "подсудим")),
    ("witness", ("guvoh", "свидетел")),
    ("judge", ("sudya", "raislik", "судья", "председател")),
)
_LONGEST = 1000  # characters; a table without full stops is one endless "sentence"
_YES = ("ha", "da", "albatta", "shunday")
_NO = ("yo'q", "yoq", "net", "aslo")
_CLAIM = re.compile(r"\W*(?:da'?vo arizasi|iskovo\w* zayavleni\w*)\s*(?:$|[.:,;(№\d]|[^.]{0,80}(?:to'g'risida|haqida|undirish|vziskani))")
_OBJECTION = re.compile(
    r"^\W*(?:e'tiroz|vozrajeni|otziv na|javobgarning tushuntirish|ob'yasneni\w* otvetchik)"
    r"|^\W*(?:da'?vo ariza|iskovo\w* zayavleni)[^.]{0,40}(?:e'tiroz|vozrajeni)"
)


@dataclass(frozen=True)
class Statement:
    document_id: str
    text: str
    role: CaseRole
    speaker: str | None = None
    time: str | None = None
    # The question a bare "yes" or "no" answers; it means nothing without it.
    answers: str | None = None

    @property
    def agrees(self) -> bool | None:
        first = next(iter(re.findall(r"[a-z']+", normalize(self.text))), "")
        return True if first in _YES else False if first in _NO else None


@dataclass(frozen=True)
class Record:
    statements: list[Statement]
    is_hearing: bool
    overlaps: int = 0  # turns where people talked at once
    unnamed: bool = False  # nobody wrote who the speakers are
    guessed: bool = False  # roles come from how the judge addressed people


def sentences(text: str) -> list[str]:
    text = text.replace("\r\n", "\n").replace("\r", "\n")
    # PDF extraction breaks lines mid-sentence; rejoin those before splitting.
    # A line that starts with a date or a number of a list is a row of its own.
    text = re.sub(r"(?<![.!?:;\n])\n+(?=[a-zа-яёўқғҳ0-9])(?!\d{1,2}[./-]\d{1,2}[./-]\d{2}|\d{1,3}[.)]\s)", " ", text)
    parts = (" ".join(part.split()) for part in re.split(r"(?<=[.!?…])\s+|\n+", text))
    return [piece for part in parts if part for piece in textwrap.wrap(part, _LONGEST, break_on_hyphens=False)]


def read(document: AICaseDocumentInput) -> Record:
    turns = _turns(document.text)
    if turns:
        return _hearing(document.document_id, turns)
    role = _author(document.text)
    said = sentences(document.text)
    # A shop receipt has only short lines; it still has to be represented.
    kept = [s for s in said if len(s) >= 12] or textwrap.wrap(", ".join(said), _LONGEST)[:1]
    return Record([Statement(document.document_id, s, role) for s in kept], False)


def role_in(label: str) -> CaseRole | None:
    label = normalize(label)
    return next((role for role, words in _ROLES if any(normalize(word) in label for word in words)), None)


def _author(text: str) -> CaseRole:
    """Whose word a paper is, by its own title: the first line that names it.

    An objection and a ruling mention the claim too, so its name inside a
    sentence says nothing.
    """
    for line in text[:700].splitlines():
        # Capitals make a title even when the scan glued it to the text around it.
        capitals = " ".join(re.findall(r"[^\W\d_a-zа-яёўқғҳ]{2}[^\Wa-zа-яёўқғҳ'’‘ʻʼ`]*(?:['’‘ʻʼ`][^\Wa-zа-яёўқғҳ]+)*|[A-ZА-ЯЎҚҒҲ]['’‘ʻʼ`][A-ZА-ЯЎҚҒҲ]+", line))
        for title in (normalize(line.strip()), normalize(capitals)):
            if _OBJECTION.search(title):
                return "respondent"
            if _CLAIM.match(title):
                return "claimant"
    return "document"


def _turns(text: str) -> list[tuple[str, str, bool, str]]:
    """(speaker, time, overlapped, words) of a hearing record; empty for other papers."""
    turns: list[list] = []
    for line in text.splitlines():
        if head := _TURN.match(line):
            turns.append([" ".join(head["speaker"].split()), head["time"], bool(head["note"]), ""])
        elif turns and line.strip():
            turns[-1][3] = f"{turns[-1][3]} {line.strip()}".strip()
    return [tuple(turn) for turn in turns if turn[3]] if len(turns) >= 2 else []


def _hearing(document_id: str, turns: Sequence[tuple[str, str, bool, str]]) -> Record:
    roles = {speaker: role_in(speaker) for speaker, *_ in turns}
    unnamed = not any(roles.values())
    if unnamed:
        roles = _roles_from_talk(turns)
    statements: list[Statement] = []
    asked: tuple[str, str] | None = None  # who asked, what
    for speaker, time, _, words in turns:
        base = Statement(document_id, "", roles[speaker] or "other", speaker, time)
        parts = sentences(words)
        for i, part in enumerate(parts):
            answer = replace(base, text=part)
            if i == 0 and asked and asked[0] != speaker and answer.agrees is not None and len(part.split()) <= 3:
                statements.append(replace(answer, answers=asked[1]))
            elif len(part) >= 12:
                statements.append(answer)
        asked = (speaker, parts[-1]) if parts and parts[-1].endswith("?") else None
    return Record(statements, True, sum(turn[2] for turn in turns), unnamed, unnamed and any(roles.values()))


def _roles_from_talk(turns: Sequence[tuple[str, str, bool, str]]) -> dict[str, CaseRole | None]:
    """The judge says "Javobgar, ..." and the next voice is the respondent."""
    votes: dict[str, Counter] = {speaker: Counter() for speaker, *_ in turns}
    for (speaker, _, _, words), (following, *_) in zip(turns, turns[1:]):
        if following == speaker:
            continue
        for sentence in sentences(words):
            called = role_in(sentence.split(",")[0]) if "," in sentence[:40] else None
            if called and called != "judge":
                votes[following][called] += 1
                votes[speaker]["judge"] += 1
    return {speaker: (count.most_common(1)[0][0] if count else None) for speaker, count in votes.items()}
