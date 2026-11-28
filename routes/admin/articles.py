
from flask import abort, render_template, request
from flask_login import current_user, login_required
from sqlalchemy import Select, or_, select
from sqlalchemy.orm import selectinload

from models import Article, ArticleTranslation, Category, User
from models.extensions import db

from . import admin_bp


# ============================================================
# Configuration
# ============================================================

SUPPORTED_LANGUAGES: frozenset[str] = frozenset({
    "en",
    "fa",
})

ALLOWED_ROLES: frozenset[str] = frozenset({
    "admin",
    "editor",
})

STATUS_GROUPS: dict[str, tuple[str, ...]] = {
    "published": ("approved", "published"),
    "archived": ("archived",),
    "rejected": ("rejected",),
    "changes_requested": ("changes_requested",),
}

ALLOWED_STATUSES: tuple[str, ...] = tuple(
    status
    for statuses in STATUS_GROUPS.values()
    for status in statuses
)

ALLOWED_SORT_OPTIONS: frozenset[str] = frozenset({
    "newest",
    "oldest",
    "recently_updated",
    "title_asc",
    "title_desc",
})

DEFAULT_PER_PAGE: int = 20

ALLOWED_PAGE_SIZES: frozenset[int] = frozenset({
    10,
    20,
    50,
    100,
})

MAX_SEARCH_LENGTH: int = 200


# ============================================================
# Validation and Permissions
# ============================================================

def validate_language(lang: str) -> None:
    """
    Ensure that the requested interface language is supported.
    """

    if lang not in SUPPORTED_LANGUAGES:
        abort(404)


def require_article_permission() -> None:
    """
    Allow administrators and editors to access article management.
    """

    role_codes: set[str] = {
        user_role.role.code
        for user_role in current_user.user_roles
    }

    if not role_codes.intersection(ALLOWED_ROLES):
        abort(403)


# ============================================================
# Request Filters
# ============================================================

def get_search_query() -> str:
    """
    Retrieve and normalize the article search query.
    """

    search: str = request.args.get("search", "").strip()

    return search[:MAX_SEARCH_LENGTH]


def get_status_group() -> str:
    """
    Retrieve the currently selected editorial status group.
    """

    group: str = request.args.get(
        "status",
        "published",
    ).strip()

    if group not in STATUS_GROUPS:
        return "published"

    return group


def get_category_filter() -> str:
    """
    Retrieve the selected literary category slug.
    """

    return request.args.get("category", "").strip()


def get_language_filter() -> str:
    """
    Retrieve the selected article language.

    Article language is independent of the interface language.
    """

    language: str = request.args.get(
        "language",
        "",
    ).strip()

    if language not in SUPPORTED_LANGUAGES:
        return ""

    return language


def get_sort_option() -> str:
    """
    Retrieve and validate the requested sorting option.
    """

    sort: str = request.args.get(
        "sort",
        "recently_updated",
    ).strip()

    if sort not in ALLOWED_SORT_OPTIONS:
        return "recently_updated"

    return sort


def get_page_number() -> int:
    """
    Retrieve a valid positive pagination page number.
    """

    page: int = request.args.get(
        "page",
        1,
        type=int,
    )

    return max(page, 1)


def get_page_size() -> int:
    """
    Retrieve and validate the number of articles per page.
    """

    per_page: int = request.args.get(
        "per_page",
        DEFAULT_PER_PAGE,
        type=int,
    )

    if per_page not in ALLOWED_PAGE_SIZES:
        return DEFAULT_PER_PAGE

    return per_page


# ============================================================
# Database Query
# ============================================================

def build_articles_query() -> Select[tuple[ArticleTranslation]]:
    """
    Build the base query for articles that have received
    an editorial decision.

    Drafts, pending submissions, and soft-deleted articles
    are excluded.
    """

    stmt = (
        select(ArticleTranslation)
        .join(ArticleTranslation.article)
        .where(
            Article.deleted_at.is_(None),
            ArticleTranslation.status.in_(ALLOWED_STATUSES),
        )
        .options(
            selectinload(ArticleTranslation.article)
            .selectinload(Article.author),

            selectinload(ArticleTranslation.article)
            .selectinload(Article.category),
        )
    )

    return stmt


# ============================================================
# Search and Filtering
# ============================================================

def apply_search_filter(
    stmt: Select[tuple[ArticleTranslation]],
    search: str,
) -> Select[tuple[ArticleTranslation]]:
    """
    Search articles by title, summary, or author username.
    """

    if not search:
        return stmt

    # Escape SQL LIKE wildcard characters so they are
    # treated as ordinary characters in the search query.
    escaped_search: str = (
        search
        .replace("\\", "\\\\")
        .replace("%", "\\%")
        .replace("_", "\\_")
    )

    search_pattern: str = f"%{escaped_search}%"

    return stmt.where(
        or_(
            ArticleTranslation.title.ilike(
                search_pattern,
                escape="\\",
            ),

            ArticleTranslation.summary.ilike(
                search_pattern,
                escape="\\",
            ),

            Article.author.has(
                User.username.ilike(
                    search_pattern,
                    escape="\\",
                )
            ),
        )
    )


def apply_category_filter(
    stmt: Select[tuple[ArticleTranslation]],
    category: str,
) -> Select[tuple[ArticleTranslation]]:
    """
    Filter articles by literary category.
    """

    if not category:
        return stmt

    return stmt.where(
        Article.category.has(
            Category.slug == category
        )
    )


def apply_language_filter(
    stmt: Select[tuple[ArticleTranslation]],
    language: str,
) -> Select[tuple[ArticleTranslation]]:
    """
    Filter articles by their content language.
    """

    if not language:
        return stmt

    return stmt.where(
        ArticleTranslation.language == language
    )


def apply_status_filter(
    stmt: Select[tuple[ArticleTranslation]],
    group: str,
) -> Select[tuple[ArticleTranslation]]:
    """
    Filter articles by one of the four editorial status groups.
    """

    statuses: tuple[str, ...] = STATUS_GROUPS[group]

    return stmt.where(
        ArticleTranslation.status.in_(statuses)
    )


# ============================================================
# Sorting
# ============================================================

def apply_sorting(
    stmt: Select[tuple[ArticleTranslation]],
    sort: str,
) -> Select[tuple[ArticleTranslation]]:
    """
    Apply a validated sorting option.

    The article ID provides deterministic ordering when
    multiple articles have identical timestamps or titles.
    """

    if sort == "newest":
        return stmt.order_by(
            ArticleTranslation.created_at.desc(),
            ArticleTranslation.id.desc(),
        )

    if sort == "oldest":
        return stmt.order_by(
            ArticleTranslation.created_at.asc(),
            ArticleTranslation.id.asc(),
        )

    if sort == "title_asc":
        return stmt.order_by(
            ArticleTranslation.title.asc(),
            ArticleTranslation.id.asc(),
        )

    if sort == "title_desc":
        return stmt.order_by(
            ArticleTranslation.title.desc(),
            ArticleTranslation.id.desc(),
        )

    return stmt.order_by(
        ArticleTranslation.updated_at.desc(),
        ArticleTranslation.id.desc(),
    )


# ============================================================
# Status Statistics
# ============================================================

def get_status_counts(
    search: str = "",
    category: str = "",
    language: str = "",
) -> dict[str, int]:
    """
    Count articles in each editorial status group.

    Counts respect the current search, category, and language
    filters but are independent of the selected status group.
    """

    from sqlalchemy import func

    stmt = (
        select(
            ArticleTranslation.status,
            func.count(ArticleTranslation.id),
        )
        .join(ArticleTranslation.article)
        .where(
            Article.deleted_at.is_(None),
            ArticleTranslation.status.in_(ALLOWED_STATUSES),
        )
    )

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
                    User.username.ilike(
                        pattern,
                        escape="\\",
                    )
                ),
            )
        )

    if category:
        stmt = stmt.where(
            Article.category.has(
                Category.slug == category
            )
        )

    if language:
        stmt = stmt.where(
            ArticleTranslation.language == language
        )

    stmt = stmt.group_by(
        ArticleTranslation.status
    )

    results = db.session.execute(stmt).all()

    raw_counts: dict[str, int] = {
        status: count
        for status, count in results
    }

    status_counts: dict[str, int] = {
        group: sum(
            raw_counts.get(status, 0)
            for status in statuses
        )
        for group, statuses in STATUS_GROUPS.items()
    }

    return status_counts


# ============================================================
# Literary Categories
# ============================================================

def get_categories() -> list[Category]:
    """
    Retrieve literary categories for the category filter.
    """

    stmt = (
        select(Category)
        .order_by(
            Category.sort_order.asc(),
            Category.slug.asc(),
        )
    )

    categories: list[Category] = list(
        db.session.scalars(stmt).all()
    )

    return categories


# ============================================================
# All Articles Route
# ============================================================

@admin_bp.route(
    "/<lang>/admin/articles",
    methods=["GET"],
)
@login_required
def all_articles(lang: str):
    """
    Display articles organized into four editorial groups:

        - Published
        - Archived
        - Rejected
        - Changes Requested

    This endpoint is read-only and does not modify articles.
    """

    # --------------------------------------------------------
    # 1. Validate language and permissions
    # --------------------------------------------------------

    validate_language(lang)
    require_article_permission()

    # --------------------------------------------------------
    # 2. Retrieve request parameters
    # --------------------------------------------------------

    active_status: str = get_status_group()
    search: str = get_search_query()
    category: str = get_category_filter()
    language: str = get_language_filter()
    sort: str = get_sort_option()
    page: int = get_page_number()
    per_page: int = get_page_size()

    # --------------------------------------------------------
    # 3. Retrieve available literary categories
    # --------------------------------------------------------

    categories: list[Category] = get_categories()

    valid_categories: set[str] = {
        item.slug
        for item in categories
    }

    if category and category not in valid_categories:
        category = ""

    # --------------------------------------------------------
    # 4. Build the base article query
    # --------------------------------------------------------

    stmt = build_articles_query()

    # --------------------------------------------------------
    # 5. Apply search and content filters
    # --------------------------------------------------------

    stmt = apply_search_filter(
        stmt,
        search,
    )

    stmt = apply_category_filter(
        stmt,
        category,
    )

    stmt = apply_language_filter(
        stmt,
        language,
    )

    # --------------------------------------------------------
    # 6. Calculate article counts
    # --------------------------------------------------------

    status_counts: dict[str, int] = get_status_counts(
        search=search,
        category=category,
        language=language,
    )

    total_articles: int = sum(
        status_counts.values()
    )

    # --------------------------------------------------------
    # 7. Filter by selected editorial status
    # --------------------------------------------------------

    stmt = apply_status_filter(
        stmt,
        active_status,
    )

    # --------------------------------------------------------
    # 8. Apply sorting
    # --------------------------------------------------------

    stmt = apply_sorting(
        stmt,
        sort,
    )

    # --------------------------------------------------------
    # 9. Validate pagination boundaries
    # --------------------------------------------------------

    selected_total: int = status_counts[active_status]

    total_pages: int = max(
        1,
        (selected_total + per_page - 1) // per_page,
    )

    page = min(
        page,
        total_pages,
    )

    # --------------------------------------------------------
    # 10. Retrieve paginated articles
    # --------------------------------------------------------

    pagination = db.paginate(
        stmt,
        page=page,
        per_page=per_page,
        max_per_page=max(ALLOWED_PAGE_SIZES),
        error_out=False,
        count=False,
    )

    articles: list[ArticleTranslation] = list(
        pagination.items
    )

    # --------------------------------------------------------
    # 11. Prepare pagination information
    # --------------------------------------------------------

    has_previous: bool = page > 1
    has_next: bool = page < total_pages

    previous_page: int | None = (
        page - 1
        if has_previous
        else None
    )

    next_page: int | None = (
        page + 1
        if has_next
        else None
    )

    first_item: int = (
        (page - 1) * per_page + 1
        if articles
        else 0
    )

    last_item: int = (
        (page - 1) * per_page + len(articles)
        if articles
        else 0
    )

    # --------------------------------------------------------
    # 12. Prepare current filter information
    # --------------------------------------------------------

    filters: dict[str, str] = {
        "status": active_status,
        "search": search,
        "category": category,
        "language": language,
        "sort": sort,
    }

    # --------------------------------------------------------
    # 13. Render the All Articles page
    # --------------------------------------------------------

    return render_template(
        "admin/articles.html",

        # Interface
        lang=lang,

        # Article data
        articles=articles,
        categories=categories,

        # Editorial status information
        status_groups=STATUS_GROUPS,
        status_counts=status_counts,
        active_status=active_status,
        total_articles=total_articles,
        selected_total=selected_total,

        # Search and filtering
        filters=filters,
        search=search,
        selected_category=category,
        selected_language=language,
        selected_sort=sort,

        # Pagination
        page=page,
        per_page=per_page,
        total_pages=total_pages,
        has_previous=has_previous,
        has_next=has_next,
        previous_page=previous_page,
        next_page=next_page,
        first_item=first_item,
        last_item=last_item,
        page_sizes=sorted(ALLOWED_PAGE_SIZES),
    )
