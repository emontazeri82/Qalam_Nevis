from flask import (
  abort,
  render_template,
  request,
  redirect,
  url_for,
  flash,
)
from werkzeug.datastructures import FileStorage
from services.media_service import (
    ImageValidationError,
    MediaUploadError,
    create_media,
    destroy_cloudinary_asset,
    image_error_message,
    media_url,
    release_media,
)

from datetime import datetime, timezone

from uuid import UUID
from sqlalchemy import select
from models.extensions import db
from models import Category, Article, ArticleTranslation, MediaAsset
from flask_login import login_required, current_user

from forms.article import ArticleForm
from . import writer_bp
from utils.sanitization import sanitize_article_html

import re

from .helpers import populate_category_choices

import logging

def generate_slug(title: str) -> str:
  title = title.strip().lower()
  title = re.sub(r"[^\w\s-]", "", title)
  return ("-").join(title.split())

def unique_slug(
    title: str,
    language: str,
    exclude_translation_id: UUID | None = None,
) -> str:
  """Slug that never violates uq_article_translations_language_slug
  and is never blank (ck_article_translations_slug_nonblank)."""
  base = generate_slug(title)[:300].strip("-") or "article"
  slug = base
  counter = 2
  while True:
    query = select(ArticleTranslation.id).where(
        ArticleTranslation.language == language,
        ArticleTranslation.slug == slug,
    )
    if exclude_translation_id is not None:
        query = query.where(ArticleTranslation.id != exclude_translation_id)
    if db.session.scalar(query) is None:
        return slug
    slug = f"{base}-{counter}"
    counter += 1

def image_error_response(lang, categories, form, message, featured_image_url=None):
    """Re-render the editor (keeping the writer's text) with an image error."""
    flash(message, "error")
    return render_template(
        "writer/article_editor.html",
        lang=lang,
        categories=categories,
        form=form,
        featured_image_url=featured_image_url,
    ), 400

IMAGE_UPLOAD_FAILED = {
    "en": "The image could not be uploaded right now. Your text was kept; please try again.",
    "fa": "بارگذاری تصویر اکنون ممکن نیست. متن شما حفظ شده است؛ لطفاً دوباره تلاش کنید.",
}

logger: logging.Logger = logging.getLogger(__name__)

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
        featured_file: FileStorage | None = request.files.get("featured_image")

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
            
        media: MediaAsset | None = None
        cloudinary_public_id: str | None = None

        try:
            # Upload first: validation / Cloudinary failures must not leave
            # an open database transaction with half-created rows.
            if featured_file is not None and featured_file.filename:
                media = create_media(featured_file, current_user.id)
                cloudinary_public_id = media.storage_key

            new_article = Article(
                author_id=current_user.id,
                category_id=category_id,
                featured_image=media,
            )
            db.session.add(new_article)
            db.session.flush()

            new_translation = ArticleTranslation(
                article_id=new_article.id,
                title=title,
                language=article_language,
                slug=unique_slug(title, article_language),
                summary=excerpt,
                body_html=clean_body,
                editor_format="html",
                document_version=1,
                status=status,
                submitted_at=submitted_at,
                last_edited_by_id=current_user.id,
            )
            db.session.add(new_translation)

            db.session.commit()
        except ImageValidationError as exc:
            db.session.rollback()
            return image_error_response(
                lang, categories, form, image_error_message(exc, lang)
            )
        except MediaUploadError:
            db.session.rollback()
            return image_error_response(
                lang, categories, form, IMAGE_UPLOAD_FAILED[lang]
            )
        except Exception:
            db.session.rollback()
            if cloudinary_public_id is not None:
                destroy_cloudinary_asset(cloudinary_public_id)
            raise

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
        featured_image_url=None,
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
            featured_image_url=media_url(article.featured_image),
        )
    
    if form.validate_on_submit():
        featured_file: FileStorage | None = request.files.get("featured_image")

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
        media: MediaAsset | None = None
        cloudinary_public_id: str | None = None
        old_media_public_id: str | None = None
        old_media: MediaAsset | None = article.featured_image
        try:
            if featured_file is not None and featured_file.filename:
                media = create_media(featured_file, current_user.id)
                cloudinary_public_id = media.storage_key

            now = datetime.now(timezone.utc)

            article.category_id = category_id
            article.updated_at = now

            translation.title = title
            translation.summary = excerpt
            translation.body_html = clean_body
            translation.language = article_language
            translation.slug = unique_slug(
                title, article_language, exclude_translation_id=translation.id
            )
            translation.status = status
            translation.submitted_at = submitted_at
            translation.last_edited_by_id = current_user.id
            translation.updated_at = now

            if media is not None:
                article.featured_image = media
                if old_media is not None:
                    old_media_public_id = release_media(old_media)

            db.session.commit()
        except ImageValidationError as exc:
            db.session.rollback()
            return image_error_response(
                lang, categories, form, image_error_message(exc, lang),
                media_url(old_media),
            )
        except MediaUploadError:
            db.session.rollback()
            return image_error_response(
                lang, categories, form, IMAGE_UPLOAD_FAILED[lang],
                media_url(old_media),
            )
        except Exception:
            db.session.rollback()
            if cloudinary_public_id is not None:
                destroy_cloudinary_asset(cloudinary_public_id)
            raise

        # The replaced image is only removed from Cloudinary after the
        # database commit succeeded.
        if old_media_public_id is not None:
            destroy_cloudinary_asset(old_media_public_id)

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
        featured_image_url=media_url(article.featured_image),
    )