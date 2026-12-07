
from flask import abort
from models import User, ArticleTranslation

def get_role_codes(user: User) -> set[str]:
    return {
        user_role.role.code for user_role in user.user_roles
    }
def has_role(user: User, role_code: str) -> bool:
    return role_code in get_role_codes(user)

def has_any_role(user: User, role_codes: set[str]) -> bool:
    return bool(role_codes.intersection(get_role_codes(user)))

def require_admin(user: User) -> None:
    if not user.is_active or not has_role(user, "admin"):
        abort(403, description="Administrator access required")

def require_editorial_permission(user: User) -> None:
    if not user.is_active or not has_any_role(user, {"admin", "editor"}):
        abort(403, description="Editorial permission required")

def require_writer(user: User) -> None:
    if (not user.is_active 
        or not has_role(user, "writer")
        or has_role(user, "admin")
    ):
        abort(403, description="Writer access required")
        
def can_make_editorial_decision(
    user: User,
    translation: ArticleTranslation
) -> bool:
    return get_editorial_denial_reason(user, translation) is None


def get_editorial_denial_reason(
    user: User,
    translation: ArticleTranslation
) -> str | None:

    if not user.is_active:
        return "inactive_account"

    if not has_any_role(user, {"admin", "editor"}):
        return "unauthorized_role"

    if has_role(user, "admin"):
        return None

    if translation.article.author_id == user.id:
        return "own_article"

    if translation.status == "published":
        return "published_article"

    return None
