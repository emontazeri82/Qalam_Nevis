from models import ArticleTranslation, Article, Category
from models.extensions import db 
from sqlalchemy import select, Select
from sqlalchemy.orm import selectinload

from flask_sqlalchemy.pagination import Pagination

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
  if sort == "oldest":
    stmt = stmt.order_by(ArticleTranslation.published_at.asc().nulls_last(),
                         ArticleTranslation.id.asc(),
    )
  else:
    stmt = stmt.order_by(ArticleTranslation.published_at.desc().nulls_last(),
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
    ArticleTranslation.status.in_(('published, "archived')),
    Article.deleted_at.is_(None),
  )
  stmt = stmt.options(
      selectinload(ArticleTranslation.article).selectinload(Article.author),
      selectinload(ArticleTranslation.article).selectinload(Article.category),
      selectinload(ArticleTranslation.article).selectinload(Article.featured_image),
  )
  article: ArticleTranslation | None = db.session.scalars(stmt).one_or_none()

  return article