"""Builds app/data/laws.db: the articles of Uzbek codes, word for word from lex.uz.

    python scripts/build_laws.py             # download today's editions and rebuild
    python scripts/build_laws.py --from DIR  # rebuild from saved pages (DIR/<id>.html)

Run it after amendments; the app shows the date of the build next to every article.
"""
from __future__ import annotations

import argparse
import html
import re
import sqlite3
import sys
import time
from datetime import date
from pathlib import Path
from urllib.request import Request, urlopen

sys.path.insert(0, str(Path(__file__).parents[1]))
from app.services.ai_law.uzbek import stems  # noqa: E402

OUTPUT = Path(__file__).parents[1] / "app/data/laws.db"
# key, name shown to the judge, lex.uz document, fewest articles a sane page has
CODES = (
    ("FK", "Fuqarolik kodeksi", 111189, 370),
    ("FK", "Fuqarolik kodeksi", 180552, 795),
    ("FPK", "Fuqarolik protsessual kodeksi", 3517337, 500),
    ("OK", "Oila kodeksi", 104720, 215),
    ("MK", "Mehnat kodeksi", 6257288, 590),
    ("SK", "Soliq kodeksi", 4674902, 495),
    ("JK", "Jinoyat kodeksi", 111453, 400),
    ("JPK", "Jinoyat-protsessual kodeksi", 111460, 765),
    ("IPK", "Iqtisodiy protsessual kodeksi", 3523891, 385),
    ("MJTK", "Ma'muriy javobgarlik to'g'risidagi kodeks", 97664, 665),
)
_BLOCK = re.compile(
    r'<div class="(ACT_TEXT|CLAUSE_DEFAULT|TEXT_HEADER_DEFAULT|CHANGES_ORIGINS)\b[^"]*"[^>]*>'
    r'.*?<div name="-?\d+" id="-?(\d+)">(.*?)</div></div>',
    re.S,
)
_ARTICLE = re.compile(r"(\d+)([⁰¹²³⁴⁵⁶⁷⁸⁹]*)\s*-\s*modda\.?\s*(.*)", re.S)
_AMENDED = re.compile(r"(\d{4})-yil (\d+)-(\w+)dagi")
_MONTHS = "yanvar fevral mart aprel may iyun iyul avgust sentabr oktabr noyabr dekabr".split()
_SUPERSCRIPT = str.maketrans("0123456789", "⁰¹²³⁴⁵⁶⁷⁸⁹")


def _text(markup: str) -> str:
    markup = re.sub(
        r"<sup[^>]*>(.*?)</sup>", lambda m: re.sub("<[^>]+>", "", m[1]).translate(_SUPERSCRIPT), markup, flags=re.S | re.I
    )
    return re.sub(r"\s+", " ", html.unescape(re.sub("<[^>]+>", "", markup))).strip()


def parse(page: str) -> list[dict]:
    """Articles in order: number, title, chapter, paragraphs, anchor, last amendment."""
    articles: list[dict] = []
    chapter = ""
    for kind, anchor, markup in _BLOCK.findall(page):
        text = _text(markup)
        if not text:
            continue
        if kind == "TEXT_HEADER_DEFAULT":
            chapter = text
        elif kind == "CLAUSE_DEFAULT" and (found := _ARTICLE.match(text)):
            articles.append(
                {"number": found[1] + found[2], "title": found[3].strip(" ."), "chapter": chapter,
                 "anchor": anchor, "paragraphs": [], "amended": None}
            )
        elif kind == "ACT_TEXT" and articles:
            articles[-1]["paragraphs"].append(text)
        elif kind == "CHANGES_ORIGINS" and articles:
            for year, month, day in ((int(y), _MONTHS.index(m) + 1, int(d)) for y, d, m in _AMENDED.findall(text) if m in _MONTHS):
                stamp = date(year, month, day).isoformat()
                articles[-1]["amended"] = max(stamp, articles[-1]["amended"] or "")
    return [article for article in articles if article["paragraphs"]]


def load(document: int, saved: Path | None) -> str:
    if saved:
        return (saved / f"{document}.html").read_text(encoding="utf-8", errors="ignore")
    time.sleep(1)
    request = Request(f"https://lex.uz/docs/-{document}", headers={"User-Agent": "Mozilla/5.0"})
    return urlopen(request, timeout=90).read().decode("utf-8", errors="ignore")


def main() -> None:
    options = argparse.ArgumentParser(description=__doc__)
    options.add_argument("--from", dest="saved", type=Path)
    saved = options.parse_args().saved

    draft = OUTPUT.with_suffix(".new")
    draft.unlink(missing_ok=True)
    db = sqlite3.connect(draft)
    db.executescript(
        """
        CREATE TABLE meta (key TEXT PRIMARY KEY, value TEXT);
        CREATE TABLE articles (
            id INTEGER PRIMARY KEY, code TEXT, law TEXT, number TEXT, title TEXT,
            chapter TEXT, text TEXT, url TEXT, amended TEXT, UNIQUE (code, number)
        );
        CREATE VIRTUAL TABLE search USING fts5(title, chapter, body, content='', tokenize='unicode61');
        """
    )
    for code, law, document, expected in CODES:
        articles = parse(load(document, saved))
        if len(articles) < expected:
            raise SystemExit(f"{law}: only {len(articles)} articles, expected {expected}. The page layout changed?")
        for a in articles:
            text = "\n".join(a["paragraphs"])
            row = db.execute(
                "INSERT INTO articles (code, law, number, title, chapter, text, url, amended) VALUES (?,?,?,?,?,?,?,?)",
                (code, law, a["number"], a["title"], a["chapter"], text, f"https://lex.uz/docs/-{document}#-{a['anchor']}", a["amended"]),
            )
            db.execute(
                "INSERT INTO search (rowid, title, chapter, body) VALUES (?,?,?,?)",
                (row.lastrowid, *(" ".join(stems(part)) for part in (a["title"], a["chapter"], text))),
            )
        print(f"{law:45}{len(articles):5} articles, last amended {max(a['amended'] or '' for a in articles)}")
    db.execute("INSERT INTO meta VALUES ('built', ?)", (date.today().isoformat(),))
    db.commit()
    db.execute("INSERT INTO search(search) VALUES ('optimize')")
    db.commit()
    db.execute("VACUUM")
    db.close()
    draft.replace(OUTPUT)
    print(f"{OUTPUT} {OUTPUT.stat().st_size / 1e6:.1f} MB")


if __name__ == "__main__":
    main()
