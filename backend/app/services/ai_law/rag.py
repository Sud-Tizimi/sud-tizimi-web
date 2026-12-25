"""Finds the articles of law a case turns on, with their exact text.

Articles come from the table of typical situations (issues.py), each tied to
the facts that raised it. Word search is deliberately not used to add more: it
finds similar wording, not applicable law, and no article is better than a
wrong one.
"""
from __future__ import annotations

import re

from app.api.schemas.ai_analysis import AICaseFactualSynthesis, AIMatchedSource
from app.services.ai_law import laws
from app.services.ai_law.issues import CRIME, DEBT, FAMILY, LABOR, TAX, issues_of

DOMAIN_CODES = {
    DEBT: ("FK",),
    FAMILY: ("OK",),
    LABOR: ("MK",),
    TAX: ("SK",),
    CRIME: ("JK",),
}
_CATEGORY_DOMAINS = {
    "oilaviy": FAMILY,
    "mehnat": LABOR,
    "fuqarolik": DEBT,
    "soliq": TAX,
    "jinoyat": CRIME,
}


def retrieve_case_sources(synthesis: AICaseFactualSynthesis, limit: int = 14) -> list[AIMatchedSource]:
    """Articles for the kinds of dispute the case may be, most relevant first."""
    domains = [candidate.domain for candidate in synthesis.candidate_legal_domains]
    asked = {
        key: [*question.yes, *question.no, *question.witnesses]
        for question in synthesis.questions for key in question.articles
    }
    names = {key: question.name for question in synthesis.questions for key in question.articles}
    facts = [(fact.fact_id, fact.statement) for fact in synthesis.facts]
    return _find(facts, domains, limit, {key: (names[key], ids) for key, ids in asked.items()})


def retrieve_sources(query: str, limit: int = 3, category_hint: str | None = None) -> list[AIMatchedSource]:
    """Articles for one document, by the category its classifier gave it."""
    domains = [domain for word, domain in _CATEGORY_DOMAINS.items() if word in (category_hint or "")]
    sentences = [part for part in re.split(r"(?<=[.!?])\s+|\n+", query) if part.strip()]
    found = _find([(str(i), sentence) for i, sentence in enumerate(sentences)], domains, limit)
    return [source.model_copy(update={"fact_ids": []}) for source in found]


def _find(
    facts: list[tuple[str, str]],
    domains: list[str],
    limit: int,
    asked: dict[str, tuple[str, list[str]]] | None = None,
) -> list[AIMatchedSource]:
    codes = [code for domain in domains for code in DOMAIN_CODES.get(domain, ())]
    raised: dict[str, tuple[str, list[str]]] = {}  # article -> (why, facts)
    for fact_id, statement in facts:
        for issue in issues_of(statement, domains):
            for key in issue.articles:
                ids = raised.setdefault(key, (issue.name, []))[1]
                if fact_id not in ids:
                    ids.append(fact_id)

    # What the questions of the case rest on is always there, even if no phrase raised it.
    for key, (name, ids) in (asked or {}).items():
        raised.setdefault(key, (name, ids))

    # The law of the dispute itself goes before the rules of proof; within each, what more facts call for.
    order = sorted(raised, key=lambda key: (key.split(":")[0] not in codes, -len(raised[key][1])))
    said = dict(facts)
    result = []
    for key in order[:limit]:
        article = laws.get(*key.split(":"))
        if article is None:  # repealed since the table was written; a test keeps this from going unnoticed
            continue
        reason, fact_ids = raised[key]
        result.append(
            AIMatchedSource(
                law=article.law,
                article=article.name,
                title=article.title,
                excerpt=laws.excerpt(article, " ".join([reason, *(said[i] for i in fact_ids)])),
                relevance=0.95,
                source_id=key,
                source_url=article.url,
                category_path=article.chapter or None,
                reason=reason,
                amended=article.amended,
                fact_ids=fact_ids,
            )
        )
    return result
