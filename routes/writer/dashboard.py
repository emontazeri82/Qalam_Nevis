from flask import abort, render_template, Blueprint
from  flask_login import login_required, current_user
from sqlalchemy import select
from models.extensions import db
from models import Article, ArticleTranslation

dashboard_bp = Blueprint("dashboard", __name__)
@dashboard_bp.route("/<lang>/writer/")
@login_required
def writer_dashboard(lang: str):
    if lang not in ("en", "fa"):
        abort(404)

    role_codes = {
        user_role.role.code
        for user_role in current_user.user_roles
    }

    if "writer" not in role_codes and "admin" not in role_codes:
        abort(403)
    articles = db.session.scalars(
        select(ArticleTranslation)
        .join(Article, ArticleTranslation.article_id == Article.id)
        .where(Article.author_id == current_user.id)
      ).all()

    return render_template(
        "writer/dashboard.html",
        lang=lang,
        articles=articles,
    )