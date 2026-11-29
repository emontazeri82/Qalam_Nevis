from models import ArticleTranslation, Article, Category
from models.extensions import db, cache
from sqlalchemy import select, Select
from sqlalchemy.orm import selectinload

from flask_sqlalchemy.pagination import Pagination

def build_article_list_cache_key(
    article_language: str,
    category_slug: str | None,
    sort: str,
    page: int,
    per_page: int,
    status: str,
) -> str:
    category: str = category_slug or "all"

    return (
        f"public:articles:{status}:{category}:"
        f"{article_language}:{sort}:{page}:{per_page}"
    )

def get_public_articles(
    article_language: str,
    category_slug: str | None = None,
    sort: str = "newest",
    page: int = 1,
    per_page: int = 12,
    status: str = "published",
) -> Pagination:
  stmt = (select(ArticleTranslation)
      .join(ArticleTranslation.article)
      .where(ArticleTranslation.language == article_language,
             ArticleTranslation.status == status,
             Article.deleted_at.is_(None)
      )
  )
  if category_slug is not None:
    stmt = stmt.where(Article.category.has(Category.slug == category_slug))

  stmt = stmt.options(
    selectinload(ArticleTranslation.article).selectinload(Article.author),
    selectinload(ArticleTranslation.article).selectinload(Article.category),
    selectinload(ArticleTranslation.article).selectinload(Article.featured_image),
  )
  sort_column = (
    ArticleTranslation.archived_at
    if status == "archived"
    else ArticleTranslation.published_at
  )

  if sort == "oldest":
      stmt = stmt.order_by(
          sort_column.asc().nulls_last(),
          ArticleTranslation.id.asc(),
      )
  else:
      stmt = stmt.order_by(
          sort_column.desc().nulls_last(),
          ArticleTranslation.id.asc(),
      )
  pagination = db.paginate(
    stmt,
    page=page,
    per_page=per_page,
    max_per_page=48,
    error_out=False,
  )
  return pagination

def get_public_article(
    article_language: str,
    slug: str,
) -> ArticleTranslation | None:
  stmt: Select[tuple[ArticleTranslation]] = select(ArticleTranslation).join(
    ArticleTranslation.article
  ).where(
    ArticleTranslation.slug == slug,
    ArticleTranslation.language == article_language,
    ArticleTranslation.status.in_(("published", "archived")),
    Article.deleted_at.is_(None),
  )
  stmt = stmt.options(
      selectinload(ArticleTranslation.article).selectinload(Article.author),
      selectinload(ArticleTranslation.article).selectinload(Article.category),
      selectinload(ArticleTranslation.article).selectinload(Article.featured_image),
  )
  article: ArticleTranslation | None = db.session.scalars(stmt).one_or_none()

  return article