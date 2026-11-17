from flask import (
  Blueprint,
  abort,
  render_template,
  request,
  redirect,
  url_for,
  flash,
)

from datetime import datetime, timezone

from uuid import UUID
from sqlalchemy import select
from models.extensions import db
from models import Category, Article, ArticleTranslation
from flask_login import login_required, current_user

from forms.article import ArticleForm

from utils.sanitization import sanitize_article_html

import re

from .helpers import populate_category_choices

def generate_slug(title: str) -> str:
  title = title.strip().lower()
  title = re.sub(r"[^\w\s-]", "", title)
  return ("-").join(title.split())

writer_bp = Blueprint("writer", __name__)


@writer_bp.route("/<lang>/writer/articles/new", methods=["POST", "GET"])
@login_required
def writer_new_article(lang: str):
    if lang not in ("en", "fa"):
        abort(404, description="unsupported language.")

    role_codes = {
        user_role.role.code
        for user_role in current_user.user_roles
    }
    if "writer" not in role_codes and "admin" not in role_codes:
        abort(403, description="You do not have permission to access this page.")

    form = ArticleForm(lang=lang)
    categories = populate_category_choices(form, lang)
    
    if form.validate_on_submit():
        title = form.title.data.strip()
        category = form.category.data.strip()
        article_language = form.article_language.data.strip()
        excerpt = (form.excerpt.data or "").strip()
        body = (form.body.data or "").strip()
        action = form.action.data
        if action not in ("draft", "submit"):
          abort(400, description="Invalid article action.")

        status = "submitted" if action == "submit" else "draft"
        submitted_at = datetime.now(timezone.utc) if action == "submit" else None

        clean_body = sanitize_article_html(body)

        try:
          category_id = UUID(category)
        except ValueError:
            abort(400, description="Invalid category ID.")

        selected_category = db.session.get(Category, category_id)

        if not selected_category or not selected_category.is_active:
            abort(400, description="Category not found or inactive.")

      
        new_article = Article(
            author_id=current_user.id,
            category_id=category_id
        )
        db.session.add(new_article)
        db.session.flush()

        slug = generate_slug(title)
        new_translation = ArticleTranslation(
            article_id=new_article.id,
            title=title,
            language=article_language,
            slug=slug,
            summary=excerpt,
            body_html=clean_body,
            editor_format="html",
            document_version=1,
            status=status,
            submitted_at=submitted_at,
        )
        db.session.add(new_translation)
        db.session.commit()

        if action == "submit":
            flash(
                "مقاله شما با موفقیت برای بررسی ارسال شد."
                if lang == "fa"
                else "Your article was submitted for review successfully.",
                "success"
            )
        else:
            flash(
                "پیش‌نویس مقاله با موفقیت ذخیره شد."
                if lang == "fa"
                else "Your article draft was saved successfully.",
                "success"
            )
        return redirect(url_for("dashboard.writer_dashboard", lang=lang))
    if request.method == "POST" and form.errors:
        flash(
            "لطفاً خطاهای فرم را بررسی و اصلاح کنید."
            if lang == "fa"
            else "Please review and correct the form errors.",
            "error"
        )
    return render_template(
        "writer/article_editor.html",
        lang=lang,
        categories=categories,
        form=form,
    )

@writer_bp.route(
    "/<lang>/writer/articles/<uuid:article_id>/edit",
    methods=["POST", "GET"]
)
@login_required
def writer_edit_article(lang: str, article_id: UUID):
    if lang not in ("en", "fa"):
        abort(404, description="Unsupported language.")

    article = db.session.get(Article, article_id)

    if article is None:
        abort(404, description="Article not found.")

    if article.author_id != current_user.id:
        abort(403, description="You do not have permission to edit this article.")

    translation = db.session.scalar(
        select(ArticleTranslation)
        .where(ArticleTranslation.article_id == article.id)
    )
    if translation is None: 
        abort(404, description="Article translation not found.")

    if translation.status != "draft":
        abort(403, description="You cannot edit this article because it is not a draft.")

    form = ArticleForm(lang=lang)
    categories = populate_category_choices(form, lang)

    if request.method == "GET":
        form.title.data = translation.title
        form.excerpt.data = translation.summary
        form.body.data = translation.body_html
        form.article_language.data = translation.language
        form.category.data = str(article.category_id)

        return render_template(
            "writer/article_editor.html",
            lang=lang,
            categories=categories,
            form=form,
        )
    
    if form.validate_on_submit():
        title = form.title.data.strip()
        category = form.category.data.strip()
        article_language = form.article_language.data.strip()
        excerpt = (form.excerpt.data or "").strip()
        body = (form.body.data or "").strip()
        action = form.action.data

        if action not in ("draft", "submit"):
            abort(400, description="Invalid article action.")
        status = "submitted" if action == "submit" else "draft"
        submitted_at = datetime.now(timezone.utc) if action == "submit" else None

        clean_body = sanitize_article_html(body)

        try:
            category_id = UUID(category)
        except ValueError:
            abort(400, description="Invalid category ID.")
        selected_category = db.session.get(Category, category_id)

        if selected_category is None or not selected_category.is_active:
            abort(400, description="Category not found or inactive.")
        
        article.category_id = category_id

        translation.title = title
        translation.summary = excerpt
        translation.body_html = clean_body
        translation.language = article_language
        translation.slug = generate_slug(title)
        translation.status = status
        translation.submitted_at = submitted_at

        db.session.commit()
        if action == "submit":
            flash(
                "مقاله شما با موفقیت برای بررسی ارسال شد."
                if lang == "fa"
                else "Your article was submitted for review successfully.",
                "success"
            )
        else:
            flash(
                "پیش‌نویس مقاله با موفقیت ذخیره شد."
                if lang == "fa"
                else "Your article draft was saved successfully.",
                "success"
            )

        return redirect(
            url_for("dashboard.writer_dashboard", lang=lang)
        )
    
    if request.method == "POST" and form.errors:
        flash(
            "لطفاً خطاهای فرم را بررسی و اصلاح کنید."
            if lang == "fa"
            else "Please review and correct the form errors.",
            "error"
        )

    return render_template(
        "writer/article_editor.html",
        lang=lang,
        categories=categories,
        form=form,
    )