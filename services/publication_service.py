
from datetime import datetime, timezone
from uuid import UUID

from sqlalchemy import select

from models import (
    Article,
    ArticleTranslation,
    ArticleStatusHistory,
)
from models.extensions import db


ALLOWED_ACTIONS: frozenset[str] = frozenset({
    "publish",
    "unpublish",
    "republish",
})


class PublicationError(Exception):

    def __init__(self, code: str) -> None:

        self.code: str = code

        super().__init__(code)


def change_publication_status(
    translation_id: UUID,
    actor_id: UUID,
    action: str,
    expected_version: int,
) -> ArticleTranslation:

    if action not in ALLOWED_ACTIONS:
        raise PublicationError("invalid_transition")

    # Retrieve and lock the article translation.

    stmt = (
        select(ArticleTranslation)
        .join(ArticleTranslation.article)
        .where(
            ArticleTranslation.id == translation_id,
            Article.deleted_at.is_(None),
        )
        .with_for_update(of=ArticleTranslation)
    )

    translation: ArticleTranslation | None = (
        db.session.scalar(stmt)
    )

    if translation is None:
        raise PublicationError("not_found")

    # Prevent actions on outdated article versions.

    if translation.lock_version != expected_version:
        raise PublicationError("stale_version")

    old_status: str = translation.status

    now: datetime = datetime.now(timezone.utc)

    # First publication

    if action == "publish":

        if (
            translation.status != "approved"
            or translation.published_at is not None
        ):
            raise PublicationError("invalid_transition")

        translation.status = "published"
        translation.published_at = now

        note: str = "Article published for the first time."

    # Unpublish an existing publication

    elif action == "unpublish":

        if (
            translation.status != "published"
            or translation.published_at is None
        ):
            raise PublicationError("invalid_transition")

        translation.status = "approved"

        # Preserve the original publication date.

        note = "Article unpublished."

    # Republish a previously published article

    elif action == "republish":

        if (
            translation.status != "approved"
            or translation.published_at is None
        ):
            raise PublicationError("invalid_transition")

        translation.status = "published"

        # Preserve the original publication date.

        note = "Article republished."

    else:

        raise PublicationError("invalid_transition")

    # Increment the article version.

    translation.lock_version += 1

    # Record publication history.

    history: ArticleStatusHistory = ArticleStatusHistory(
        article_translation_id=translation.id,
        changed_by_id=actor_id,
        old_status=old_status,
        new_status=translation.status,
        note=note,
    )

    db.session.add(history)
    db.session.flush()

    return translation
