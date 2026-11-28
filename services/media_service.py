from uuid import UUID
from typing import Any
from werkzeug.datastructures import FileStorage

from PIL import Image, UnidentifiedImageError

import logging
import cloudinary.uploader
import cloudinary.utils
from sqlalchemy import func, select

from models.media_asset import MediaAsset
from models.article import Article
from models.article_translation import ArticleTranslation
from models.extensions import db

from services.cloudinary_service import upload_image
from services.image_optimizer import optimize_image



logger: logging.Logger = logging.getLogger(__name__)

MAX_IMAGE_SIZE: int = 30 * 1024 * 1024
MAX_ALLOWED_PIXELS: int = 40_000_000

Image.MAX_IMAGE_PIXELS = MAX_ALLOWED_PIXELS

class ImageValidationError(ValueError):
    """The uploaded file is not an acceptable image (user error)."""


class MediaUploadError(Exception):
    """Cloudinary upload failed (configuration, permission or network error)."""


IMAGE_ERROR_MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "Filename is required": "Please select an image.",
        "Filename is too long": "The image filename is too long.",
        "Unsupported image type": "Only JPG, PNG, and WEBP images are allowed.",
        "Image dimensions exceed maximum limit": "Image resolution must not exceed 40 million pixels.",
        "Image format does not match MIME type": "The image format does not match its file type.",
        "Invalid image file": "The selected image is invalid or corrupted.",
        "Image exceeds maximum size": "Image size must not exceed 30 MiB.",
        "Image optimization failed": "We couldn't process your image. Please try another image.",
    },
    "fa": {
        "Filename is required": "لطفاً یک تصویر انتخاب کنید.",
        "Filename is too long": "نام فایل تصویر بیش از حد طولانی است.",
        "Unsupported image type": "فقط تصاویر JPG، PNG و WEBP مجاز هستند.",
        "Image dimensions exceed maximum limit": "وضوح تصویر نباید بیشتر از ۴۰ میلیون پیکسل باشد.",
        "Image format does not match MIME type": "فرمت تصویر با نوع فایل مطابقت ندارد.",
        "Invalid image file": "تصویر انتخاب‌شده نامعتبر یا خراب است.",
        "Image exceeds maximum size": "حجم تصویر نباید بیشتر از ۳۰ مگابایت باشد.",
        "Image optimization failed": "پردازش تصویر انجام نشد. لطفاً تصویر دیگری انتخاب کنید.",
    },
}


def image_error_message(exc: Exception, lang: str) -> str:
    message: str = str(exc)

    messages: dict[str, str] = IMAGE_ERROR_MESSAGES.get(
        lang,
        IMAGE_ERROR_MESSAGES["en"],
    )

    return messages.get(message, "تصویر معتبر نیست." if lang == "fa" else "Invalid image.")


def media_url(media: MediaAsset | None) -> str | None:
    if media is None:
        return None
    url, _ = cloudinary.utils.cloudinary_url(
        media.storage_key,
        resource_type="image",
        secure=True,
    )
    return url


def destroy_cloudinary_asset(public_id: str) -> None:
    """Best-effort removal of an uploaded asset. Never raises."""
    try:
        result: dict[str, Any] = cloudinary.uploader.destroy(public_id)
        if result.get("result") != "ok":
            logger.warning("Cloudinary deletion was not confirmed: %s", result)
    except Exception:
        logger.exception("Cloudinary cleanup failed for %s", public_id)


def release_media(media: MediaAsset) -> str | None:
    """
    Delete a MediaAsset row if nothing references it any more.
    Returns the Cloudinary public_id to destroy AFTER the transaction commits,
    or None when the asset is still in use.
    """
    in_use: int = db.session.scalar(
        select(func.count()).select_from(Article)
        .where(Article.featured_image_id == media.id)
    ) or 0
    in_use += db.session.scalar(
        select(func.count()).select_from(ArticleTranslation)
        .where(ArticleTranslation.cover_media_id == media.id)
    ) or 0
    if in_use:
        return None
    public_id: str = media.storage_key
    db.session.delete(media)
    return public_id

def save_media(
    upload_result: dict[str, Any], 
    uploaded_by_id: UUID, 
    file: FileStorage,
    optimized_file: FileStorage
) -> MediaAsset:
  filename: str | None = file.filename
  if not filename or not filename.strip():
      raise ImageValidationError("Filename is required")
  media = MediaAsset(
    storage_key=upload_result["public_id"],
    uploaded_by_id=uploaded_by_id,
    original_filename=filename,
    mime_type=optimized_file.mimetype,
    size_bytes=upload_result["bytes"],
    width=upload_result.get("width"),
    height=upload_result.get("height"),
  )
  db.session.add(media)
  return media

def create_media(
      file: FileStorage,
      uploaded_by_id: UUID,
) -> MediaAsset:
    validate_image(file)
    validate_image_size(file)
    verify_image(file)

    try:
        optimized_file: FileStorage = optimize_image(file)
    except (ValueError, OSError) as exc:
        logger.warning("Image optimization failed: %s", exc)
        raise ImageValidationError("Image optimization failed") from exc
        
    
    try:
      try:
          upload_result: dict[str, Any] = upload_image(optimized_file)
      except Exception as exc:
          logger.exception("Cloudinary upload failed")
          raise MediaUploadError(str(exc)) from exc

      try:
          media = save_media(upload_result, uploaded_by_id, file, optimized_file)
          return media
      except Exception:
          public_id: str | None = upload_result.get("public_id")
          if public_id:
              destroy_cloudinary_asset(public_id)
          raise
    finally:
        optimized_file.close()

def validate_image(file: FileStorage) -> None:
    filename = file.filename

    if not filename or not filename.strip():
        raise ImageValidationError("Filename is required")
    if len(filename) > 255:
        raise ImageValidationError("Filename is too long")
     
    mime_type: str = file.mimetype

    allowed_types: set[str] = {
        "image/jpeg",
        "image/png",
        "image/webp",
    }

    if mime_type not in allowed_types:
        raise ImageValidationError("Unsupported image type")
    
def verify_image(file: FileStorage) -> None:

    try:
        with Image.open(file.stream) as image:
            width, height = image.size
            total_pixels: int = width * height

            if total_pixels > MAX_ALLOWED_PIXELS:
                raise ImageValidationError("Image dimensions exceed maximum limit")
            
            allowed_formats: dict[str, str] = {
                "image/jpeg": "JPEG",
                "image/png": "PNG",
                "image/webp": "WEBP",
            }
            mime_type: str = file.mimetype
            actual_format: str | None = image.format

            expected_format : str | None = allowed_formats.get(mime_type)
            if expected_format is None:
                raise ImageValidationError("Unsupported image type")

            if actual_format != expected_format:
                raise ImageValidationError("Image format does not match MIME type")
            image.verify()

    except (UnidentifiedImageError, OSError, Image.DecompressionBombError) as exc:
        raise ImageValidationError("Invalid image file") from exc
    finally:
        file.stream.seek(0)
    
def validate_image_size(file: FileStorage) -> None:

    try: 
        file.stream.seek(0, 2)
        size: int = file.stream.tell()

        if size > MAX_IMAGE_SIZE:
            raise ImageValidationError("Image exceeds maximum size")
    finally:
        file.stream.seek(0)
    