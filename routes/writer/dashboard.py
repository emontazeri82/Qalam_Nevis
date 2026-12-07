
from flask import abort, render_template, Blueprint
from flask_login import login_required, current_user

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from models.extensions import db
from models import Article, ArticleTranslation

from services.authorization_service import require_writer, has_role

dashboard_bp = Blueprint("dashboard", __name__)


@dashboard_bp.route("/<lang>/writer/")
@login_required
def writer_dashboard(lang: str):

    if lang not in ("en", "fa"):
        abort(404)

    require_writer(current_user)

    is_editor: bool = has_role(current_user, "editor")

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
        is_editor=is_editor,
    )
