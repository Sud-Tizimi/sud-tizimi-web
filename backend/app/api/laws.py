"""Full text of one article of law, for the judge to read next to the case."""
from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from ..services.ai_law import laws
from .deps import get_current_user

router = APIRouter(prefix="/laws", tags=["laws"], dependencies=[Depends(get_current_user)])


class ArticleResponse(BaseModel):
    law: str
    article: str
    title: str
    chapter: str
    text: str
    url: str
    amended: str | None  # last amendment lex.uz lists, ISO date
    edition: str  # the day the text was taken from lex.uz


@router.get("/{code}/{number}", response_model=ArticleResponse)
def read_article(code: str, number: str) -> ArticleResponse:
    article = laws.get(code, number)
    if article is None:
        raise HTTPException(status_code=404, detail="article_not_found")
    return ArticleResponse(
        law=article.law, article=article.name, title=article.title, chapter=article.chapter,
        text=article.text, url=article.url, amended=article.amended, edition=laws.edition(),
    )
