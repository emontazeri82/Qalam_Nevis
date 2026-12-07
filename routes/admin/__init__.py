from flask import Blueprint

from flask_login import current_user
from services.authorization_service import get_role_codes

admin_bp: Blueprint = Blueprint("admin", __name__)

@admin_bp.context_processor
def inject_permissions() -> dict[str, bool]:
    role_codes: set[str] = set()

    if current_user.is_authenticated and current_user.is_active:
        role_codes = get_role_codes(current_user)
    return {
        "is_admin": "admin" in role_codes,
        "is_editor": "editor" in role_codes,
        "is_writer": "writer" in role_codes,
    }

from . import editorial_reviews
from . import articles
from . import dashboard
from . import writers
