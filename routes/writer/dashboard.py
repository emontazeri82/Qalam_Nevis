
from flask import abort, render_template, Blueprint
from flask_login import login_required, current_user

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from models.extensions import db
from models import Article, ArticleTranslation

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/<lang>/writer/")
@login_required
def writer_dashboard(lang: str):

    if lang not in ("en", "fa"):
        abort(404)

    role_codes: set[str] = {
        user_role.role.code
        for user_role in current_user.user_roles
    }

    if "writer" not in role_codes and "admin" not in role_codes:
        abort(403)

    stmt = (
        select(ArticleTranslation)
        .join(
            Article,
            ArticleTranslation.article_id == Article.id,
        )
        .where(
            Article.author_id == current_user.id,
            Article.deleted_at.is_(None),
        )
        .options(
            selectinload(ArticleTranslation.reviews)
        )
        .order_by(
            ArticleTranslation.created_at.desc()
        )
    )

    articles: list[ArticleTranslation] = list(
        db.session.scalars(stmt).all()
    )

    return render_template(
        "writer/dashboard.html",
        lang=lang,
        articles=articles,
        writer=current_user,
    )
