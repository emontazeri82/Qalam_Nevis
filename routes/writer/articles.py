
import logging
import re

from datetime import datetime, timezone
from uuid import UUID

from flask import (
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask_login import current_user, login_required
from sqlalchemy import select
from werkzeug.datastructures import FileStorage

from forms.article import ArticleForm
from models import (
    Article,
    ArticleTranslation,
    Category,
    EditorialReview,
    MediaAsset,
)
from models.extensions import db
from services.media_service import (
    ImageValidationError,
    MediaUploadError,
    create_media,
    destroy_cloudinary_asset,
    image_error_message,
    media_url,
    release_media,
)
from utils.sanitization import sanitize_article_html

from . import writer_bp
from .helpers import populate_category_choices


logger: logging.Logger = logging.getLogger(__name__)

IMAGE_UPLOAD_FAILED: dict[str, str] = {
    "en": (
        "The image could not be uploaded right now. "
        "Your text was kept; please try again."
    ),
    "fa": (
        "بارگذاری تصویر اکنون ممکن نیست. "
        "متن شما حفظ شده است؛ لطفاً دوباره تلاش کنید."
    ),
}


def generate_slug(title: str) -> str:
    title = title.strip().lower()
    title = re.sub(r"[^\w\s-]", "", title)
    return "-".join(title.split())


def unique_slug(
    title: str,
    language: str,
    exclude_translation_id: UUID | None = None,
) -> str:
    """
    Generate a unique article slug for a given language.
    """

    base: str = generate_slug(title)[:300].strip("-") or "article"
    slug: str = base
    counter: int = 2

    while True:
        query = select(ArticleTranslation.id).where(
            ArticleTranslation.language == language,
            ArticleTranslation.slug == slug,
        )

        if exclude_translation_id is not None:
            query = query.where(
                ArticleTranslation.id != exclude_translation_id
            )

        if db.session.scalar(query) is None:
            return slug

        slug = f"{base}-{counter}"
        counter += 1


def image_error_response(
    lang: str,
    categories: list,
    form: ArticleForm,
    message: str,
    featured_image_url: str | None = None,
    latest_feedback: EditorialReview | None = None,
    is_editing: bool = False,
    is_revision: bool = False,
):
    """
    Re-render the editor after an image upload error.

    Keep the writer's entered text and editorial feedback.
    """

    flash(message, "error")

    return render_template(
        "writer/article_editor.html",
        lang=lang,
        categories=categories,
        form=form,
        featured_image_url=featured_image_url,
        latest_feedback=latest_feedback,
        is_editing=is_editing,
        is_revision=is_revision,
    ), 400


# ============================================================
# CREATE NEW ARTICLE
# ============================================================

@writer_bp.route(
    "/<lang>/writer/articles/new",
    methods=["GET", "POST"],
)
@login_required
def writer_new_article(lang: str):

    if lang not in ("en", "fa"):
        abort(404, description="Unsupported language.")

    role_codes: set[str] = {
        user_role.role.code
        for user_role in current_user.user_roles
    }

    if "writer" not in role_codes and "admin" not in role_codes:
        abort(
            403,
            description="You do not have permission to access this page.",
        )

    form = ArticleForm(lang=lang)
    categories = populate_category_choices(form, lang)

    if form.validate_on_submit():

        featured_file: FileStorage | None = request.files.get(
            "featured_image"
        )

        title: str = form.title.data.strip()
        category: str = form.category.data.strip()
        article_language: str = form.article_language.data.strip()
        excerpt: str = (form.excerpt.data or "").strip()
        body: str = (form.body.data or "").strip()
        action: str = form.action.data

        if action not in ("draft", "submit"):
            abort(400, description="Invalid article action.")

        status: str = (
            "submitted" if action == "submit" else "draft"
        )

        submitted_at: datetime | None = (
            datetime.now(timezone.utc)
            if action == "submit"
            else None
        )

        clean_body: str = sanitize_article_html(body)

        try:
            category_id: UUID = UUID(category)
        except ValueError:
            abort(400, description="Invalid category ID.")

        selected_category: Category | None = db.session.get(
            Category,
            category_id,
        )

        if selected_category is None or not selected_category.is_active:
            abort(
                400,
                description="Category not found or inactive.",
            )

        media: MediaAsset | None = None
        cloudinary_public_id: str | None = None

        try:

            if featured_file is not None and featured_file.filename:

                media = create_media(
                    featured_file,
                    current_user.id,
                )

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
                slug=unique_slug(
                    title,
                    article_language,
                ),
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
                lang=lang,
                categories=categories,
                form=form,
                message=image_error_message(exc, lang),
            )

        except MediaUploadError:

            db.session.rollback()

            return image_error_response(
                lang=lang,
                categories=categories,
                form=form,
                message=IMAGE_UPLOAD_FAILED[lang],
            )

        except Exception:

            db.session.rollback()

            if cloudinary_public_id is not None:
                destroy_cloudinary_asset(
                    cloudinary_public_id
                )

            raise

        if action == "submit":

            flash(
                (
                    "مقاله شما با موفقیت برای بررسی ارسال شد."
                    if lang == "fa"
                    else "Your article was submitted for review successfully."
                ),
                "success",
            )

        else:

            flash(
                (
                    "پیش‌نویس مقاله با موفقیت ذخیره شد."
                    if lang == "fa"
                    else "Your article draft was saved successfully."
                ),
                "success",
            )

        return redirect(
            url_for(
                "dashboard.writer_dashboard",
                lang=lang,
            )
        )

    if request.method == "POST" and form.errors:

        flash(
            (
                "لطفاً خطاهای فرم را بررسی و اصلاح کنید."
                if lang == "fa"
                else "Please review and correct the form errors."
            ),
            "error",
        )

    return render_template(
        "writer/article_editor.html",
        lang=lang,
        categories=categories,
        form=form,
        featured_image_url=None,
        latest_feedback=None,
        is_editing=False,
        is_revision=False,
    )


# ============================================================
# EDIT ARTICLE / REVISE ARTICLE
# ============================================================

@writer_bp.route(
    "/<lang>/writer/articles/<uuid:article_id>/edit",
    methods=["GET", "POST"],
)
@login_required
def writer_edit_article(
    lang: str,
    article_id: UUID,
):

    if lang not in ("en", "fa"):
        abort(
            404,
            description="Unsupported language.",
        )

    article: Article | None = db.session.get(
        Article,
        article_id,
    )

    if article is None:
        abort(
            404,
            description="Article not found.",
        )

    if article.author_id != current_user.id:
        abort(
            403,
            description=(
                "You do not have permission to edit this article."
            ),
        )

    translation: ArticleTranslation | None = db.session.scalar(
        select(ArticleTranslation).where(
            ArticleTranslation.article_id == article.id
        )
    )

    if translation is None:
        abort(
            404,
            description="Article translation not found.",
        )

    # Only drafts and requested revisions are editable.
    if translation.status not in {
        "draft",
        "changes_requested",
    }:
        abort(
            403,
            description=(
                "This article cannot be edited in its current status."
            ),
        )

    is_revision: bool = (
        translation.status == "changes_requested"
    )

    # --------------------------------------------------------
    # LOAD LATEST EDITORIAL FEEDBACK
    # --------------------------------------------------------

    latest_feedback: EditorialReview | None = None

    if is_revision:

        feedback_stmt = (
            select(EditorialReview)
            .where(
                EditorialReview.article_translation_id
                == translation.id,
                EditorialReview.decision
                == "changes_requested",
            )
            .order_by(
                EditorialReview.created_at.desc(),
                EditorialReview.id.desc(),
            )
            .limit(1)
        )

        latest_feedback = db.session.scalar(
            feedback_stmt
        )

    form = ArticleForm(lang=lang)
    categories = populate_category_choices(
        form,
        lang,
    )

    # --------------------------------------------------------
    # GET: LOAD EXISTING ARTICLE
    # --------------------------------------------------------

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
            featured_image_url=media_url(
                article.featured_image
            ),
            latest_feedback=latest_feedback,
            is_editing=True,
            is_revision=is_revision,
        )

    # --------------------------------------------------------
    # POST: SAVE OR RESUBMIT ARTICLE
    # --------------------------------------------------------

    if form.validate_on_submit():

        featured_file: FileStorage | None = request.files.get(
            "featured_image"
        )

        title: str = form.title.data.strip()
        category: str = form.category.data.strip()
        article_language: str = form.article_language.data.strip()
        excerpt: str = (form.excerpt.data or "").strip()
        body: str = (form.body.data or "").strip()
        action: str = form.action.data

        if action not in ("draft", "submit"):
            abort(
                400,
                description="Invalid article action.",
            )

        now: datetime = datetime.now(timezone.utc)

        # ----------------------------------------------------
        # DETERMINE ARTICLE STATUS
        # ----------------------------------------------------

        if action == "submit":

            status: str = "submitted"
            submitted_at: datetime | None = now

        elif is_revision:

            # Keep changes_requested until writer resubmits.
            status = "changes_requested"
            submitted_at = translation.submitted_at

        else:

            status = "draft"
            submitted_at = None

        clean_body: str = sanitize_article_html(body)

        try:
            category_id: UUID = UUID(category)
        except ValueError:
            abort(
                400,
                description="Invalid category ID.",
            )

        selected_category: Category | None = db.session.get(
            Category,
            category_id,
        )

        if (
            selected_category is None
            or not selected_category.is_active
        ):
            abort(
                400,
                description="Category not found or inactive.",
            )

        media: MediaAsset | None = None
        cloudinary_public_id: str | None = None
        old_media_public_id: str | None = None

        old_media: MediaAsset | None = (
            article.featured_image
        )

        try:

            # Upload replacement image if provided.
            if (
                featured_file is not None
                and featured_file.filename
            ):

                media = create_media(
                    featured_file,
                    current_user.id,
                )

                cloudinary_public_id = media.storage_key

            # Update article metadata.
            article.category_id = category_id
            article.updated_at = now

            # Update existing translation.
            translation.title = title
            translation.summary = excerpt
            translation.body_html = clean_body
            translation.language = article_language

            translation.slug = unique_slug(
                title,
                article_language,
                exclude_translation_id=translation.id,
            )

            translation.status = status
            translation.submitted_at = submitted_at
            translation.last_edited_by_id = current_user.id
            translation.updated_at = now

            # Replace featured image if necessary.
            if media is not None:

                article.featured_image = media

                if old_media is not None:
                    old_media_public_id = release_media(
                        old_media
                    )

            db.session.commit()

        except ImageValidationError as exc:

            db.session.rollback()

            return image_error_response(
                lang=lang,
                categories=categories,
                form=form,
                message=image_error_message(
                    exc,
                    lang,
                ),
                featured_image_url=media_url(
                    old_media
                ),
                latest_feedback=latest_feedback,
                is_editing=True,
                is_revision=is_revision,
            )

        except MediaUploadError:

            db.session.rollback()

            return image_error_response(
                lang=lang,
                categories=categories,
                form=form,
                message=IMAGE_UPLOAD_FAILED[lang],
                featured_image_url=media_url(
                    old_media
                ),
                latest_feedback=latest_feedback,
                is_editing=True,
                is_revision=is_revision,
            )

        except Exception:

            db.session.rollback()

            if cloudinary_public_id is not None:
                destroy_cloudinary_asset(
                    cloudinary_public_id
                )

            raise

        # Delete replaced image only after successful commit.
        if old_media_public_id is not None:
            destroy_cloudinary_asset(
                old_media_public_id
            )

        # ----------------------------------------------------
        # SUCCESS MESSAGES
        # ----------------------------------------------------

        if action == "submit":

            flash(
                (
                    "مقاله شما با موفقیت برای بررسی ارسال شد."
                    if lang == "fa"
                    else "Your article was submitted for review successfully."
                ),
                "success",
            )

        elif is_revision:

            flash(
                (
                    "اصلاحات شما ذخیره شد. پس از تکمیل، مقاله را دوباره ارسال کنید."
                    if lang == "fa"
                    else (
                        "Your revisions were saved. "
                        "Resubmit when ready."
                    )
                ),
                "success",
            )

        else:

            flash(
                (
                    "پیش‌نویس مقاله با موفقیت ذخیره شد."
                    if lang == "fa"
                    else "Your article draft was saved successfully."
                ),
                "success",
            )

        return redirect(
            url_for(
                "dashboard.writer_dashboard",
                lang=lang,
            )
        )

    # --------------------------------------------------------
    # FORM VALIDATION ERRORS
    # --------------------------------------------------------

    if request.method == "POST" and form.errors:

        flash(
            (
                "لطفاً خطاهای فرم را بررسی و اصلاح کنید."
                if lang == "fa"
                else "Please review and correct the form errors."
            ),
            "error",
        )

    return render_template(
        "writer/article_editor.html",
        lang=lang,
        categories=categories,
        form=form,
        featured_image_url=media_url(
            article.featured_image
        ),
        latest_feedback=latest_feedback,
        is_editing=True,
        is_revision=is_revision,
    )
