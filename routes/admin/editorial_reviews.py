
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


def require_editor_permission() -> None:
    """Only administrators and editors can review articles."""

    role_codes: set[str] = {
        user_role.role.code
        for user_role in current_user.user_roles
    }

    if not role_codes.intersection({"admin", "editor"}):
        abort(403)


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
    require_editor_permission()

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
    require_editor_permission()

    # Load translation with its related article data
    translation: ArticleTranslation = (
        get_translation_for_review(translation_id)
    )
    available_decisions: list[str] = get_available_decisions(translation.status)

    # Generate Cloudinary URL for the featured image
    cover_image_url: str | None = media_url(
        translation.article.featured_image
    )

    return render_template(
        "admin/editorial_review_detail.html",
        lang=lang,
        translation=translation,
        cover_image_url=cover_image_url,
        available_decisions=available_decisions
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
    require_editor_permission()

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
