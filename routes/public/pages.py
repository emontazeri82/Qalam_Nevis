from . import public_bp
from flask import abort, request, render_template
from services.public_article_service import (
  get_public_articles, 
  get_public_article,
)
from flask_sqlalchemy.pagination import Pagination
from models import ArticleTranslation

from flask.typing import ResponseReturnValue

SECTION_TEMPLATES: dict[str, str] = {
    "stories": "stories.html",
    "reports": "reports.html",
    "criticism": "criticism.html",
    "poetry": "poetry.html",
}

@public_bp.route("/<lang>/<section>/")
def article_section(lang: str, section: str) -> ResponseReturnValue:
  if lang not in ("en", "fa"):
    abort(404, description="Unsupported language.")

  if section not in SECTION_TEMPLATES:
    abort(404, description="Unsupported section.")
  template_name: str = SECTION_TEMPLATES[section]

  article_language: str = request.args.get(
    "language",
    default=lang,
    type=str,
  )

  sort: str = request.args.get(
    "sort",
    default="newest",
    type=str,
  )

  page: int = request.args.get(
      "page",
      default=1,
      type=int,
    )
  if article_language not in ("en", "fa"):
    abort(400, description="Unsupported article language.")
  if sort not in ("oldest", "newest"):
    abort(400, description="Unsupported sorting option.")

  page = max(page, 1)

  pagination: Pagination = get_public_articles(
    article_language=article_language,
    category_slug=section,
    sort=sort,
    page=page,
    per_page=12,
  )
  return render_template(
    template_name,
    lang=lang,
    section=section,
    articles=pagination.items,
    pagination=pagination,
    total=pagination.total,
    article_language=article_language,
    sort=sort,
  )
@public_bp.route("/<lang>/articles/<slug>/")
def article_detail(lang: str, slug: str) -> ResponseReturnValue:

    if lang not in ("en", "fa"):
        abort(404)
    article_language: str = request.args.get(
       "language",
       default=lang,
       type=str,
    )
    if article_language not in ("en", "fa"):
        abort(400, description="Unsupported article language.")
    article: ArticleTranslation | None = get_public_article(
       article_language=article_language,
       slug=slug,
    )
    if article is None:
       abort(404, description="Article is not found.")
    return render_template(
       "article_detail.html",
       article=article,
       lang=lang,
    )
@public_bp.route("/<lang>/archive/")
def archive(lang: str) -> ResponseReturnValue:

    if lang not in ("en", "fa"):
        abort(404, description="Unsupported language.")

    article_language: str = request.args.get(
       "language",
       default=lang,
       type=str,
    )
    if article_language not in ("en", "fa"):
       abort(400, description="Unsupported article language.")
    sort: str = request.args.get(
       "sort",
       default="newest",
       type=str
    )
    page: int = request.args.get(
       "page",
       default=1,
       type=int,
    )
    if sort not in ("newest", "oldest"):
       abort(400, description="Unsupported sort option.")

    page = max(page, 1)

    pagination: Pagination = get_public_articles(
       article_language=article_language,
       sort=sort,
       page=page,
       per_page=12,
       status="archived",
    )
    return render_template(
        "archive.html",
        lang=lang,
        pagination=pagination,
        archive_articles=pagination.items,
        total=pagination.total,
        article_language=article_language,
        sort=sort,
    )
