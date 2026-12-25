"""The codes of Uzbekistan, word for word (app/data/laws.db, see scripts/build_laws.py)."""
from __future__ import annotations

import sqlite3
from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

from app.services.ai_law.uzbek import stems

_FILE = Path(__file__).parents[2] / "data/laws.db"
# How much a word is worth in the title, the chapter heading and the text.
_WEIGHTS = "8.0, 1.5, 1.0"
_LONGEST_QUERY = 24


@dataclass(frozen=True)
class Article:
    id: int
    code: str
    law: str
    number: str
    title: str
    chapter: str
    text: str
    url: str
    amended: str | None

    @property
    def name(self) -> str:
        return f"{self.number}-modda"


@lru_cache(maxsize=1)
def _db() -> sqlite3.Connection:
    # Read-only and shared: every request only searches.
    connection = sqlite3.connect(f"file:{_FILE}?mode=ro&immutable=1", uri=True, check_same_thread=False)
    connection.row_factory = sqlite3.Row
    return connection


def edition() -> str:
    """The day the texts were taken from lex.uz, ISO."""
    return _db().execute("SELECT value FROM meta WHERE key = 'built'").fetchone()[0]


def _article(row: sqlite3.Row) -> Article:
    return Article(**{name: row[name] for name in Article.__dataclass_fields__})


def get(code: str, number: str) -> Article | None:
    row = _db().execute("SELECT * FROM articles WHERE code = ? AND number = ?", (code, number)).fetchone()
    return _article(row) if row else None


def search(
    query: str, codes: Sequence[str], limit: int = 5, among: Iterable[int] | None = None
) -> list[tuple[Article, float]]:
    """Best articles of these codes with their score, higher is better."""
    words = [word for word, _ in Counter(stems(query)).most_common(_LONGEST_QUERY)]
    if not words or not codes:
        return []
    match = " OR ".join(f'"{word}"*' if len(word) >= 4 else f'"{word}"' for word in words)
    only = f"AND a.id IN ({','.join(str(int(i)) for i in among)})" if among is not None else ""
    rows = _db().execute(
        f"""
        SELECT a.*, -bm25(search, {_WEIGHTS}) AS score
        FROM search JOIN articles a ON a.id = search.rowid
        WHERE search MATCH ? AND a.code IN ({','.join('?' * len(codes))}) {only}
        ORDER BY score DESC LIMIT ?
        """,
        (match, *codes, limit),
    ).fetchall()
    return [(_article(row), row["score"]) for row in rows]


def excerpt(article: Article, query: str, longest: int = 420) -> str:
    """The paragraphs of the article that speak about ``query``, unchanged."""
    paragraphs = article.text.split("\n")
    wanted = set(stems(query))
    if len(article.text) <= longest:
        return article.text
    best = max(range(len(paragraphs)), key=lambda i: (len(wanted & set(stems(paragraphs[i]))), -i))
    # The opening paragraph carries the rule; the best one may be further down.
    chosen = sorted({0, best})
    size = sum(len(paragraphs[i]) for i in chosen)
    for i in range(best + 1, len(paragraphs)):
        if size + len(paragraphs[i]) > longest:
            break
        chosen.append(i)
        size += len(paragraphs[i])
    result, previous = "", -1
    for i in sorted(set(chosen)):
        result += ("\n" if i == previous + 1 else "\n…\n") + paragraphs[i] if result else paragraphs[i]
        previous = i
    return result
