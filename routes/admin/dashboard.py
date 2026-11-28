
from uuid import UUID

from flask import (
    abort,
    flash,
    redirect,
    render_template,
    request,
    url_for,
)
from flask.typing import ResponseReturnValue
from flask_login import login_required, current_user
from flask_sqlalchemy.pagination import Pagination

from sqlalchemy import Select, or_, select
from sqlalchemy.orm import selectinload

from models import Article, ArticleTranslation, Category, User
from models.extensions import db

from services.publication_service import (
    PublicationError,
    change_publication_status,
)

from . import admin_bp


SUPPORTED_LANGUAGES: frozenset[str] = frozenset({"en", "fa"})

ALLOWED_ROLES: frozenset[str] = frozenset({"admin", "editor"})

ALLOWED_PUBLICATION_FILTERS: frozenset[str] = frozenset({
    "approved",
    "published",
    "unpublished",
})

ALLOWED_SORT_OPTIONS: frozenset[str] = frozenset({
    "newest",
    "oldest",
    "title_asc",
})

DEFAULT_PER_PAGE: int = 20
MAX_SEARCH_LENGTH: int = 200


# --------------------------------------------------
# Permissions
# --------------------------------------------------

def validate_language(lang: str) -> None:

    if lang not in SUPPORTED_LANGUAGES:
        abort(404)


def require_publication_permission() -> None:

    role_codes: set[str] = {
        user_role.role.code
        for user_role in current_user.user_roles
    }

    if not role_codes.intersection(ALLOWED_ROLES):
        abort(403)


# --------------------------------------------------
# Dashboard filters
# --------------------------------------------------

def get_publication_filter() -> str:

    status: str = request.args.get(
        "status",
        default="approved",
        type=str,
    )

    if status not in ALLOWED_PUBLICATION_FILTERS:
        return "approved"

    return status


def get_search_query() -> str:

    search: str = request.args.get(
        "search",
        default="",
        type=str,
    ).strip()

    return search[:MAX_SEARCH_LENGTH]


def get_language_filter() -> str:

    language: str = request.args.get(
        "language",
        default="",
        type=str,
    )

    if language not in SUPPORTED_LANGUAGES:
        return ""

    return language


def get_sort_option() -> str:

    sort: str = request.args.get(
        "sort",
        default="newest",
        type=str,
    )

    if sort not in ALLOWED_SORT_OPTIONS:
        return "newest"

    return sort


def get_page_number() -> int:

    page: int = request.args.get(
        "page",
        default=1,
        type=int,
    )

    return max(page, 1)


# --------------------------------------------------
# Database query
# --------------------------------------------------

def build_dashboard_query(
    status: str,
    search: str,
    category_slug: str,
    article_language: str,
    sort: str,
) -> Select[tuple[ArticleTranslation]]:

    stmt = (
        select(ArticleTranslation)
        .join(ArticleTranslation.article)
        .where(
            Article.deleted_at.is_(None),
            ArticleTranslation.status.in_(
                ("approved", "published")
            ),
        )
        .options(
            selectinload(
                ArticleTranslation.article
            ).selectinload(Article.author),

            selectinload(
                ArticleTranslation.article
            ).selectinload(Article.category),
        )
    )

    # Publication status

    if status == "approved":

        stmt = stmt.where(
            ArticleTranslation.status == "approved",
            ArticleTranslation.published_at.is_(None),
        )

    elif status == "published":

        stmt = stmt.where(
            ArticleTranslation.status == "published",
        )

    elif status == "unpublished":

        stmt = stmt.where(
            ArticleTranslation.status == "approved",
            ArticleTranslation.published_at.is_not(None),
        )

    # Search

    if search:

        escaped_search: str = (
            search
            .replace("\\", "\\\\")
            .replace("%", "\\%")
            .replace("_", "\\_")
        )

        pattern: str = f"%{escaped_search}%"

        stmt = stmt.where(
            or_(
                ArticleTranslation.title.ilike(
                    pattern,
                    escape="\\",
                ),
                ArticleTranslation.summary.ilike(
                    pattern,
                    escape="\\",
                ),
                Article.author.has(
                    or_(
                        User.display_name.ilike(
                            pattern,
                            escape="\\",
                        ),
                        User.username.ilike(
                            pattern,
                            escape="\\",
                        ),
                    )
                ),
            )
        )

    # Category filter

    if category_slug:

        stmt = stmt.where(
            Article.category.has(
                Category.slug == category_slug
            )
        )

    # Article language filter

    if article_language:

        stmt = stmt.where(
            ArticleTranslation.language == article_language
        )

    # Sorting

    if sort == "oldest":

        stmt = stmt.order_by(
            ArticleTranslation.created_at.asc(),
            ArticleTranslation.id.asc(),
        )

    elif sort == "title_asc":

        stmt = stmt.order_by(
            ArticleTranslation.title.asc(),
            ArticleTranslation.id.asc(),
        )

    else:

        stmt = stmt.order_by(
            ArticleTranslation.created_at.desc(),
            ArticleTranslation.id.asc(),
        )

    return stmt


# --------------------------------------------------
# Dashboard page
# --------------------------------------------------

@admin_bp.route("/<lang>/admin/")
@login_required
def admin_dashboard(lang: str) -> ResponseReturnValue:

    validate_language(lang)
    require_publication_permission()

    active_tab: str = get_publication_filter()
    search: str = get_search_query()
    selected_language: str = get_language_filter()
    sort: str = get_sort_option()
    page: int = get_page_number()

    selected_category: str = request.args.get(
        "category",
        default="",
        type=str,
    )

    categories: list[Category] = list(
        db.session.scalars(
            select(Category).order_by(
                Category.sort_order.asc(),
                Category.slug.asc(),
            )
        ).all()
    )

    valid_categories: set[str] = {
        category.slug
        for category in categories
    }

    if selected_category not in valid_categories:
        selected_category = ""

    stmt = build_dashboard_query(
        status=active_tab,
        search=search,
        category_slug=selected_category,
        article_language=selected_language,
        sort=sort,
    )

    pagination: Pagination = db.paginate(
        stmt,
        page=page,
        per_page=DEFAULT_PER_PAGE,
        max_per_page=DEFAULT_PER_PAGE,
        error_out=False,
    )

    last_page: int = max(pagination.pages, 1)

    if page > last_page:

        return redirect(
            url_for(
                "admin.admin_dashboard",
                lang=lang,
                status=active_tab,
                search=search,
                category=selected_category,
                language=selected_language,
                sort=sort,
                page=last_page,
            )
        )

    return render_template(
        "admin/dashboard.html",
        lang=lang,
        active_tab=active_tab,
        articles=pagination.items,
        categories=categories,
        search=search,
        selected_category=selected_category,
        selected_language=selected_language,
        sort=sort,
        pagination=pagination,
        total=pagination.total,
    )


# --------------------------------------------------
# Publication actions
# --------------------------------------------------

@admin_bp.route(
    "/<lang>/admin/articles/<uuid:translation_id>/publication",
    methods=["POST"],
)
@login_required
def publication_action(
    lang: str,
    translation_id: UUID,
) -> ResponseReturnValue:

    validate_language(lang)
    require_publication_permission()

    action: str = request.form.get(
        "action",
        default="",
        type=str,
    )

    if action not in {"publish", "unpublish", "republish"}:
        abort(400)

    expected_version: int | None = request.form.get(
        "lock_version",
        type=int,
    )

    if expected_version is None or expected_version < 1:
        abort(400)

    try:

        change_publication_status(
            translation_id=translation_id,
            actor_id=current_user.id,
            action=action,
            expected_version=expected_version,
        )

        db.session.commit()

    except PublicationError as exc:

        db.session.rollback()

        error_messages: dict[str, tuple[str, str]] = {
            "not_found": (
                "Article not found.",
                "مقاله یافت نشد.",
            ),
            "invalid_transition": (
                "This publication action is no longer available.",
                "این عملیات انتشار دیگر امکان‌پذیر نیست.",
            ),
            "stale_version": (
                "The article has changed. Refresh the page and try again.",
                "مقاله تغییر کرده است. صفحه را تازه‌سازی کنید.",
            ),
        }

        message = error_messages.get(
            exc.code,
            (
                "Publication action failed.",
                "عملیات انتشار ناموفق بود.",
            ),
        )

        flash(
            message[1] if lang == "fa" else message[0],
            "error",
        )

        destination: str = request.form.get(
            "current_status",
            default="approved",
            type=str,
        )

        if destination not in ALLOWED_PUBLICATION_FILTERS:
            destination = "approved"

        return redirect(
            url_for(
                "admin.admin_dashboard",
                lang=lang,
                status=destination,
            )
        )

    except Exception:

        db.session.rollback()
        raise

    if action == "unpublish":

        destination = "unpublished"

        flash(
            "انتشار مقاله با موفقیت لغو شد."
            if lang == "fa"
            else "Article unpublished successfully.",
            "success",
        )

    elif action == "republish":

        destination = "published"

        flash(
            "مقاله با موفقیت دوباره منتشر شد."
            if lang == "fa"
            else "Article republished successfully.",
            "success",
        )

    else:

        destination = "published"

        flash(
            "مقاله با موفقیت منتشر شد."
            if lang == "fa"
            else "Article published successfully.",
            "success",
        )

    return redirect(
        url_for(
            "admin.admin_dashboard",
            lang=lang,
            status=destination,
        )
    )
