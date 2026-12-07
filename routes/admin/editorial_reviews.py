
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
from sqlalchemy.orm import selectinload

from models import (
    Article,
    ArticleTranslation,
    EditorialReview,
    ArticleStatusHistory,
)
from models.extensions import db

from services.media_service import media_url
from services.authorization_service import (
  require_editorial_permission,
  get_editorial_denial_reason,
)
from utils.sanitization import has_meaningful_content

from . import admin_bp

ALLOWED_TRANSITIONS: dict[str, frozenset[str]] = {
    "approved": frozenset({
       "submitted",
       "in_review",
       "rejected",
       "archived", 
    }),
    "changes_requested": frozenset({
        "submitted",
        "in_review",
        "approved",
        "published",
        "rejected",
        "archived",
    }),
    "rejected": frozenset({
        "submitted",
        "in_review",
        "approved",
        "published",
        "changes_requested",
        "archived",
    }),
    "archived": frozenset({
        "submitted",
        "in_review",
        "approved",
        "published",
        "rejected",
        "changes_requested",
    }),
}
# ---------------------------------------------------------
# Helpers
# ---------------------------------------------------------

def validate_language(lang: str) -> None:
    """Allow only supported languages."""

    if lang not in ("en", "fa"):
        abort(404)


def get_translation_for_review(
    translation_id: UUID,
) -> ArticleTranslation:
    """
    Load an article translation with its:
    - Article
    - Author
    - Category
    - Featured image
    - Editorial reviews
    """

    stmt = (
        select(ArticleTranslation)
        .join(ArticleTranslation.article)
        .where(
            ArticleTranslation.id == translation_id,
            Article.deleted_at.is_(None),
        )
        .options(
            # Load article author
            selectinload(ArticleTranslation.article)
            .selectinload(Article.author),

            # Load article category
            selectinload(ArticleTranslation.article)
            .selectinload(Article.category),

            # Load featured image uploaded by writer
            selectinload(ArticleTranslation.article)
            .selectinload(Article.featured_image),

            # Load editorial review history
            selectinload(ArticleTranslation.reviews),
        )
    )

    translation: ArticleTranslation | None = (
        db.session.scalars(stmt).one_or_none()
    )

    if translation is None:
        abort(404)

    return translation

def get_available_decisions(status: str) -> list[str]:
    available_decisions: list[str] = []
    for (decision, allowed_status) in ALLOWED_TRANSITIONS.items():
        if status in allowed_status:
            available_decisions.append(decision)
    return available_decisions

def get_editorial_denial_message(
    reason: str,
    lang: str
) -> str:

    messages: dict[str, dict[str, str]] = {
        "inactive_account": {
            "en": "Your account is inactive.",
            "fa": "حساب کاربری شما غیرفعال است.",
        },
        "unauthorized_role": {
            "en": "You do not have editorial permission.",
            "fa": "شما مجوز سردبیری ندارید.",
        },
        "own_article": {
            "en": "You cannot review your own article.",
            "fa": "شما نمی‌توانید مقاله خودتان را بررسی کنید.",
        },
        "published_article": {
            "en": "Only administrators can change the status of published articles.",
            "fa": "فقط مدیران می‌توانند وضعیت مقالات منتشرشده را تغییر دهند.",
        },
    }

    fallback: dict[str, str] = {
        "en": "Editorial decision permission denied.",
        "fa": "شما مجوز ثبت تصمیم سردبیری را ندارید.",
    }

    return messages.get(reason, fallback).get(
        lang, fallback["en"]
    )
# ---------------------------------------------------------
# 1. Editorial Reviews Queue
# ---------------------------------------------------------

@admin_bp.route(
    "/<lang>/admin/editorial-reviews",
    methods=["GET"],
)
@login_required
def editorial_reviews(lang: str):

    validate_language(lang)
    require_editorial_permission(current_user)

    stmt = (
        select(ArticleTranslation)
        .join(ArticleTranslation.article)
        .where(
            ArticleTranslation.status.in_(
                ("submitted", "in_review")
            ),
            Article.deleted_at.is_(None),
        )
        .options(
            # Load author
            selectinload(ArticleTranslation.article)
            .selectinload(Article.author),

            # Load category
            selectinload(ArticleTranslation.article)
            .selectinload(Article.category),
        )
        .order_by(
            ArticleTranslation.submitted_at.asc()
        )
    )

    submissions: list[ArticleTranslation] = list(
        db.session.scalars(stmt).all()
    )

    return render_template(
        "admin/editorial_reviews.html",
        lang=lang,
        submissions=submissions,
    )


# ---------------------------------------------------------
# 2. Article Review Detail
# ---------------------------------------------------------

@admin_bp.route(
    "/<lang>/admin/editorial-reviews/<uuid:translation_id>",
    methods=["GET"],
)
@login_required
def editorial_review_detail(
    lang: str,
    translation_id: UUID,
):

    validate_language(lang)
    require_editorial_permission(current_user)

    # Load translation with its related article data
    translation: ArticleTranslation = (
        get_translation_for_review(translation_id)
    )

    denial_reason: str | None = get_editorial_denial_reason(
          current_user,
          translation
      )

    available_decisions: list[str] = (
        get_available_decisions(translation.status)
        if denial_reason is None
        else []
    )

    denial_message: str | None = (
        get_editorial_denial_message(denial_reason, lang)
        if denial_reason is not None
        else None
    )

    # Generate Cloudinary URL for the featured image
    cover_image_url: str | None = media_url(
        translation.article.featured_image
    )

    return render_template(
        "admin/editorial_review_detail.html",
        lang=lang,
        translation=translation,
        cover_image_url=cover_image_url,
        available_decisions=available_decisions,
        denial_message=denial_message,
    )


# ---------------------------------------------------------
# 3. Editorial Decision
# ---------------------------------------------------------

@admin_bp.route(
    "/<lang>/admin/editorial-reviews/"
    "<uuid:translation_id>/decision",
    methods=["POST"],
)
@login_required
def editorial_decision(
    lang: str,
    translation_id: UUID,
):

    validate_language(lang)
    require_editorial_permission(current_user)

    decision: str = request.form.get(
        "decision", ""
    ).strip()

    comment: str = request.form.get(
        "comment", ""
    ).strip()

    # Validate editorial decision
    if decision not in ALLOWED_TRANSITIONS:
        abort(
            400,
            description="Invalid editorial decision.",
        )

    # Feedback is mandatory for revisions, rejection and archiving
    if decision in {"changes_requested", "rejected", "archived"}:
        if not comment:
            flash(
                "ثبت توضیحات سردبیری الزامی است."
                if lang == "fa"
                else "Editorial feedback is required.",
                "error",
            )

            return redirect(
                url_for(
                    "admin.editorial_review_detail",
                    lang=lang,
                    translation_id=translation_id,
                )
            )

    # Lock the translation row during the transaction
    # to prevent simultaneous review decisions.
    stmt = (
        select(ArticleTranslation)
        .join(ArticleTranslation.article)
        .where(
            ArticleTranslation.id == translation_id,
            Article.deleted_at.is_(None),
        )
        .with_for_update(of=ArticleTranslation)
    )

    try:
        translation: ArticleTranslation | None = (
            db.session.scalars(stmt).one_or_none()
        )

        if translation is None:
            db.session.rollback()
            abort(404)

        denial_reason: str | None = get_editorial_denial_reason(
            current_user,
            translation
        )

        if denial_reason is not None:
            denial_message: str = get_editorial_denial_message(
                denial_reason,
                lang
            )

            db.session.rollback()
            abort(403, description=denial_message)
            
        # Validate the current status against the requested decision
        if translation.status not in ALLOWED_TRANSITIONS[decision]:

            db.session.rollback()

            flash(
                "این تصمیم برای وضعیت فعلی مقاله مجاز نیست."
                if lang == "fa"
                else "This decision is not allowed for the current article status.",
                "error",
            )

            return redirect(
                url_for(
                    "admin.editorial_review_detail",
                    lang=lang,
                    translation_id=translation_id,
                )
            )
        
        if decision == "approved":
            body: str = translation.body_html or ""

            if not has_meaningful_content(body):
                db.session.rollback()
                flash(
                   "مقاله‌ای که فاقد محتوای معنادار است، قابل تأیید نیست."
                   if lang == "fa"
                   else "An article without meaningful content cannot be approved.",
                   "error",
                )

                return redirect(url_for(
                    "admin.editorial_review_detail",
                    lang=lang,
                    translation_id=translation_id,
                    )
                )
        # Preserve the previous article status
        old_status: str = translation.status

        # Create a permanent editorial review record
        review: EditorialReview = EditorialReview(
            article_translation_id=translation.id,
            reviewer_id=current_user.id,
            decision=decision,
            comment=comment or None,
        )

        db.session.add(review)

        # Record the article status transition
        status_history: ArticleStatusHistory = ArticleStatusHistory(
            article_translation_id=translation.id,
            changed_by_id=current_user.id,
            old_status=old_status,
            new_status=decision,
            note=comment or None,
        )

        db.session.add(status_history)

        # Update article status
        translation.status = decision

        # Record archive timestamp
        if decision == "archived":
            translation.archived_at = datetime.now(timezone.utc)
        elif old_status == "archived":
            translation.archived_at = None
        # Increment optimistic locking version
        translation.lock_version += 1

        # Commit editorial review, status history and article changes together
        db.session.commit()

    except Exception:
        db.session.rollback()
        raise

    messages: dict[str, str] = {
        "approved": (
            "مقاله با موفقیت تأیید شد."
            if lang == "fa"
            else "Article approved successfully."
        ),
        "changes_requested": (
            "درخواست اصلاحات با موفقیت ارسال شد."
            if lang == "fa"
            else "Revision request sent successfully."
        ),
        "rejected": (
            "مقاله با موفقیت رد شد."
            if lang == "fa"
            else "Article rejected successfully."
        ),
        "archived": (
            "مقاله با موفقیت بایگانی شد."
            if lang == "fa"
            else "Article archived successfully."
        ),
    }

    flash(
        messages[decision],
        "success",
    )

    return redirect(
        url_for(
            "admin.editorial_review_detail",
            lang=lang,
            translation_id=translation_id,
        )
    )
