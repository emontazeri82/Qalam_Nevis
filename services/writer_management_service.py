from sqlalchemy import Select, or_, select, func
from sqlalchemy.orm import selectinload

from models import User, Role, UserRole
from models.extensions import db

from services.authorization_service import has_role

from flask_sqlalchemy.pagination import Pagination

from uuid import UUID

MAX_SEARCH_LENGTH: int = 200
DEFAULT_PER_PAGE: int = 20
MAX_PER_PAGE: int = 100

ALLOWED_STATUS_FILTERS: frozenset[str] = frozenset({
    "active",
    "inactive",
})
ALLOWED_ROLE_FILTERS: frozenset[str] = frozenset({
    "writer",
    "editor",
})

ALLOWED_SORTS: frozenset[str] = frozenset({
    "newest",
    "oldest",
    "name_asc",
    "name_desc",
    "last_login",
})

def build_writer_query() -> Select[tuple[User]]:
    stmt: Select[tuple[User]] = (
      select(User)
      .where(
          User.user_roles.any(
              UserRole.role.has(Role.code == "writer")
          ),
          ~User.user_roles.any(
              UserRole.role.has(Role.code == "admin")
          )
      )
      .options(
          selectinload(User.user_roles).selectinload(UserRole.role)
      )
    )

    return stmt
def escape_like(value: str) -> str:
    value = value.replace("\\", "\\\\")
    value = value.replace("%", "\\%") 
    value = value.replace("_", "\\_")    

    return value                     
    
def get_writers(
    search: str = "",
    status: str = "",
    role: str = "",
    sort: str = "newest",
    page: int = 1,
    per_page: int = DEFAULT_PER_PAGE,
) -> Pagination:
    stmt: Select[tuple[User]] = build_writer_query()
    
    search = search.strip()[:MAX_SEARCH_LENGTH]
    escaped_search: str = escape_like(search)
    

    if escaped_search:
        pattern: str = f"%{escaped_search}%"

        stmt = stmt.where(
            or_(
                User.username.ilike(pattern, escape="\\"),
                User.display_name.ilike(pattern, escape="\\"),
                User.email.ilike(pattern, escape="\\"),
            )
        )
    status = status.strip().lower()

    if status not in ALLOWED_STATUS_FILTERS:
        status = ""

    if status == "active":
        stmt = stmt.where(
            User.is_active.is_(True)
        )
    elif status == "inactive":
        stmt = stmt.where(
            User.is_active.is_(False)
        )
    role = role.strip().lower()
    if role not in ALLOWED_ROLE_FILTERS:
        role = ""
    if role == "editor":
        stmt = stmt.where(
            User.user_roles.any(
                UserRole.role.has(Role.code == "editor")
            )
        )
    elif role == "writer":
        stmt = stmt.where(
            ~User.user_roles.any(
                UserRole.role.has(Role.code == "editor")
            )
        )
    sort = sort.strip().lower()

    if sort not in ALLOWED_SORTS:
        sort = "newest"

    if sort == "newest":
        stmt = stmt.order_by(
            User.created_at.desc(),
            User.id.asc(),
        )
    elif sort == "oldest":
        stmt = stmt.order_by(
            User.created_at.asc(),
            User.id.asc(),
        )
    elif sort == "name_asc":
        stmt = stmt.order_by(
            func.lower(User.display_name).asc(),
            User.id.asc(),
        )
    elif sort == "name_desc":
        stmt = stmt.order_by(
            func.lower(User.display_name).desc(),
            User.id.asc(),
        )
    elif sort == "last_login":
        stmt = stmt.order_by(
            User.last_login_at.desc().nulls_last(),
            User.id.asc(),
        )
    
    page = max(1, page)

    per_page = max(1, min(per_page, MAX_PER_PAGE))

    pagination: Pagination = db.paginate(
        stmt,
        page=page,
        per_page=per_page,
        max_per_page=MAX_PER_PAGE,
        error_out=False,
    )
    return pagination
def get_writer_statistics() -> dict[str, int]:
    stmt: Select[tuple[int, int, int, int]] = (
        select(
            func.count(User.id),
            func.count(User.id).filter(
                User.is_active.is_(True)
            ),
            func.count(User.id).filter(
                User.is_active.is_(False)
            ),
            func.count(User.id).filter(
                User.user_roles.any(
                    UserRole.role.has(Role.code == "editor")
                ),
            ),

        )
        .where(
            User.user_roles.any(
                UserRole.role.has(Role.code == "writer")
            ),
            ~User.user_roles.any(
                UserRole.role.has(Role.code == "admin")
            )
        )
    )

    total: int
    active_count: int
    inactive_count: int
    editor_count: int

    total, active_count, inactive_count, editor_count = (
        db.session.execute(stmt).one()
    )

    return {
        "total": total,
        "active": active_count,
        "inactive": inactive_count,
        "editors": editor_count,
    }
def get_writer_by_id(
    writer_id: UUID,
    *,
    for_update: bool = False,
) -> User | None:
    
    stmt: Select[tuple[User]] = build_writer_query()
    stmt = stmt.where(User.id == writer_id)

    if for_update:
        stmt = stmt.with_for_update()
        stmt = stmt.execution_options(populate_existing=True)

    writer: User | None = db.session.execute(stmt).scalar_one_or_none()

    return writer

def deactivate_writer(writer_id: UUID) -> User:
    
    writer: User | None = get_writer_by_id(writer_id, for_update=True)
    if writer is None:
        raise ValueError("Writer not found.")
    
    if not writer.is_active:
        raise ValueError("Writer is already inactive.")
    
    writer.is_active = False

    return writer
def reactivate_writer(writer_id: UUID) -> User:
    
    writer: User | None = get_writer_by_id(writer_id, for_update=True)
    if writer is None:
        raise ValueError("Writer not found.")
    
    if writer.is_active:
        raise ValueError("Writer is already active.")
    
    writer.is_active = True

    return writer
def assign_editor_role(writer_id: UUID) -> User:
    writer: User | None = get_writer_by_id(writer_id, for_update=True)

    if writer is None:
        raise ValueError("Writer not found.")

    if has_role(writer, "editor"):
        raise ValueError("Writer already has the Editor role.")

    stmt: Select[tuple[Role]] = (
        select(Role)
        .where(Role.code == "editor")
    )

    editor_role: Role | None = db.session.execute(stmt).scalar_one_or_none()
    if editor_role is None:
        raise ValueError("Editor role not found.")

    user_role: UserRole = UserRole(
        role=editor_role,
    )

    writer.user_roles.append(user_role)

    return writer
def remove_editor_role(writer_id: UUID) -> User:
    writer: User | None = get_writer_by_id(writer_id, for_update=True)

    if writer is None:
        raise ValueError("Writer not found.")

    if not has_role(writer, "editor"):
        raise ValueError("Writer does not have the Editor role.")

    editor_association: UserRole | None = None
    for user_role in writer.user_roles:
        if user_role.role.code == "editor": 
            editor_association = user_role
            break
    if editor_association is None:
        raise ValueError("Editor association not found.")
    
    db.session.delete(editor_association)
    db.session.flush()
    db.session.expire(writer, ["user_roles"])

    return writer