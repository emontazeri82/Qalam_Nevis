from flask import (
  abort, 
  render_template, 
  request,
  redirect,
  url_for,
  flash,
  current_app,
)
from flask.typing import ResponseReturnValue
from flask_login import current_user, login_required

from flask_sqlalchemy.pagination import Pagination

from services.authorization_service import require_admin

from services.writer_management_service import (
    get_writers,
    get_writer_by_id,
    get_writer_statistics,
    MAX_SEARCH_LENGTH,
    ALLOWED_STATUS_FILTERS,
    ALLOWED_ROLE_FILTERS,
    ALLOWED_SORTS, 
    deactivate_writer,
    reactivate_writer,
    assign_editor_role,
    remove_editor_role, 
)
from uuid import UUID
from models import User
from models.extensions import db
from forms.writer_management import WriterManagementForm 
from collections.abc import Callable

from . import admin_bp

WRITER_ACTION_HANDLERS: dict[
    str, Callable[[UUID], User]
] = {
    "deactivate": deactivate_writer,
    "reactivate": reactivate_writer,
    "assign_editor": assign_editor_role,
    "remove_editor": remove_editor_role,
}

WRITER_ACTION_SUCCESS_MESSAGES: dict[
    str, dict[str, str]
] = {
    "deactivate": {
        "en": "Writer deactivated successfully.",
        "fa": "حساب نویسنده با موفقیت غیرفعال شد.",
    },
    "reactivate": {
        "en": "Writer reactivated successfully.",
        "fa": "حساب نویسنده با موفقیت فعال شد.",
    },
    "assign_editor": {
        "en": "Editor role assigned successfully.",
        "fa": "نقش ویراستار با موفقیت اختصاص داده شد.",
    },
    "remove_editor": {
        "en": "Editor role removed successfully.",
        "fa": "نقش ویراستار با موفقیت حذف شد.",
    },
}

WRITER_ACTION_ERROR_MESSAGES: dict[
    str, dict[str, str]
] = {
    "Writer not found.": {
        "en": "Writer not found.",
        "fa": "نویسنده یافت نشد.",
    },
    "Writer is already inactive.": {
        "en": "Writer is already inactive.",
        "fa": "حساب نویسنده از قبل غیرفعال است.",
    },
    "Writer is already active.": {
        "en": "Writer is already active.",
        "fa": "حساب نویسنده از قبل فعال است.",
    },
    "Writer already has the Editor role.": {
        "en": "Writer already has the Editor role.",
        "fa": "نویسنده از قبل دارای نقش ویراستار است.",
    },
    "Editor role not found.": {
        "en": "Editor role not found.",
        "fa": "نقش ویراستار یافت نشد.",
    },
    "Writer does not have the Editor role.": {
        "en": "Writer does not have the Editor role.",
        "fa": "نویسنده دارای نقش ویراستار نیست.",
    },
    "Editor association not found.": {
        "en": "Editor association not found.",
        "fa": "ارتباط نقش ویراستار یافت نشد.",
    },
}

GENERIC_WRITER_ERROR_MESSAGES: dict[str, str] = {
    "en": "Unable to complete the writer management action.",
    "fa": "انجام عملیات مدیریت نویسنده امکان‌پذیر نیست.",
}
def get_writer_error_message(
    error: str,
    lang: str,
) -> str:

    messages: dict[str, str] | None = (
        WRITER_ACTION_ERROR_MESSAGES.get(error)
    )

    if messages is None:
        return GENERIC_WRITER_ERROR_MESSAGES[lang]

    return messages[lang]

@admin_bp.route("/<lang>/admin/writers")
@login_required
def manage_writers(lang: str) -> ResponseReturnValue:
  if lang not in ("en", "fa"):
    abort(404)

  require_admin(current_user)

  search: str = request.args.get(
    "search", "", type=str
  ).strip()[:MAX_SEARCH_LENGTH]

  status: str = request.args.get(
    "status",
    "",
    type=str,
  ).strip().lower()

  role: str = request.args.get(
    "role", "", type=str
  ).strip().lower()

  sort: str = request.args.get(
    "sort", "newest", type=str
  ).strip().lower()

  page: int = request.args.get(
    "page", 1, type=int
  )
  if status not in ALLOWED_STATUS_FILTERS:
    status = ""

  if role not in ALLOWED_ROLE_FILTERS:
      role = ""

  if sort not in ALLOWED_SORTS:
      sort = "newest"

  page = max(1, page)

  pagination: Pagination = get_writers(
     search=search,
     status=status,
     role=role,
     sort=sort,
     page=page,
  )

  statistics: dict[str, int] = get_writer_statistics()

  return render_template(
      "admin/writers.html",
      lang=lang,
      writers=pagination.items,
      statistics=statistics,
      search=search,
      selected_status=status,
      selected_role=role,
      sort=sort,
      pagination=pagination,
      writer_detail_endpoint="admin.writer_detail",
  )
@admin_bp.route("/<lang>/admin/writers/<uuid:writer_id>")
@login_required
def writer_detail(
   lang: str,
   writer_id: UUID,
) -> ResponseReturnValue:
    
    if lang not in ("en", "fa"):
       abort(404, description="Unsupported language.")
    require_admin(current_user)

    writer: User | None = get_writer_by_id(writer_id)

    if writer is None:
       abort(404, description="Writer is not found.")

    form: WriterManagementForm = WriterManagementForm(
       lang=lang
    ) 

    return render_template(
       "admin/writer_detail.html",
       lang=lang,
       form=form,
       writer=writer,
    )
@admin_bp.route(
   "/<lang>/admin/writers/<uuid:writer_id>/action",
   methods=["POST"],
)
@login_required
def writer_action(
   lang: str,
   writer_id: UUID,
) -> ResponseReturnValue:
      if lang not in ("en", "fa"):
        abort(404)

      require_admin(current_user)

      form: WriterManagementForm = WriterManagementForm(
          lang=lang
      )

      if not form.validate_on_submit():
          abort(400, description="Invalid writer management request.")

      action: str = form.action.data

      handler: Callable[[UUID], User] | None = (
         WRITER_ACTION_HANDLERS.get(action)
      ) 

      if handler is None:
         abort(400, description="Unsupported writer action.")
      try:
          handler(writer_id)
          db.session.commit()

      except ValueError as exc:
         db.session.rollback()

         error: str = str(exc)

         message: str = get_writer_error_message(
            error,
            lang,
         )
         flash(message, "warning")
         if error == "Writer not found.":
            return redirect(
               url_for(
                  "admin.manage_writers",
                  lang=lang,
               ),
               code=303,            
         )
      except Exception:
          db.session.rollback()

          current_app.logger.exception(
              "Writer management action failed: %s, writer_id=%s",
              action,
              writer_id,
          )
          flash(
              GENERIC_WRITER_ERROR_MESSAGES[lang],
              "error",
          )
      else: 
          message: str = WRITER_ACTION_SUCCESS_MESSAGES[action][lang]

          flash(message, "success")
      return redirect(
         url_for(
            "admin.writer_detail",
            lang=lang,
            writer_id=writer_id,
         ),
         code=303,
      )
         