from flask import abort, jsonify, request, Response
from flask_login import login_required, current_user
from werkzeug.datastructures import FileStorage
from models import MediaAsset
from services.media_service import (
  ImageValidationError,
  MediaUploadError,
  create_media,
  destroy_cloudinary_asset,
  image_error_message,
  media_url,
)
from . import writer_bp
from models.extensions import db
import logging

logger: logging.Logger = logging.getLogger(__name__)

@writer_bp.route("/<lang>/writer/media/upload", methods=["POST"])
@login_required
def writer_upload_media(lang: str) -> Response:
  if lang not in ("en", "fa"):
    abort(404, description="Unsupported language.")

  role_codes: set[str] = {
    user_role.role.code
    for user_role in current_user.user_roles
  }
  allowed_roles: set[str] = {"writer", "admin"}
  if role_codes.isdisjoint(allowed_roles):
    abort(403, description="Not allowed role")

  file: FileStorage | None = request.files.get("image")

  if file is None:
    abort(400, description="No image file was provided.")

  media: MediaAsset | None = None
  public_id: str | None = None
  try:
      media = create_media(file=file, uploaded_by_id=current_user.id)
      public_id = media.storage_key
      db.session.commit()

  except ImageValidationError as exc:
    db.session.rollback()
    response = jsonify({"error": image_error_message(exc, lang)})
    response.status_code = 400
    return response

  except MediaUploadError:
    db.session.rollback()
    response = jsonify({"error": "Image upload service failed. Please try again later."})
    response.status_code = 502
    return response

  except Exception:
    db.session.rollback()
    if public_id is not None:
      destroy_cloudinary_asset(public_id)
    logger.exception("Saving uploaded media failed")
    raise

  response: Response = jsonify({
     "message": "Image uploaded successfully",
     "id": str(media.id),
     "url": media_url(media)
  })
  response.status_code = 201
  return response
