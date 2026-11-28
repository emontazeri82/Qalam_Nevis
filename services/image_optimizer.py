
from io import BytesIO

from PIL import Image, ImageOps, UnidentifiedImageError
from werkzeug.datastructures import FileStorage

MAX_IMAGE_DIMENSION: int = 2400
MAX_CLOUDINARY_SIZE: int = 10 * 1024 * 1024

INITIAL_QUALITY: int = 85
MIN_QUALITY: int = 55
QUALITY_STEP: int = 10


def optimize_image(file: FileStorage) -> FileStorage:
    buffer: BytesIO = BytesIO()

    try:
        file.stream.seek(0)

        with Image.open(file.stream) as image:
            with ImageOps.exif_transpose(image) as oriented_image:

                has_transparency: bool = (
                    "A" in oriented_image.getbands()
                    or "transparency" in oriented_image.info
                )

                output_format: str = (
                    "WEBP" if has_transparency else "JPEG"
                )
                output_mode: str = (
                    "RGBA" if has_transparency else "RGB"
                )

                extension: str = (
                    "webp" if output_format == "WEBP" else "jpg"
                )
                mime_type: str = (
                    "image/webp"
                    if output_format == "WEBP"
                    else "image/jpeg"
                )

                with oriented_image.convert(output_mode) as converted_image:
                    converted_image.thumbnail(
                        (MAX_IMAGE_DIMENSION, MAX_IMAGE_DIMENSION),
                        Image.Resampling.LANCZOS,
                    )

                    for quality in range(
                        INITIAL_QUALITY,
                        MIN_QUALITY - 1,
                        -QUALITY_STEP,
                    ):
                        buffer.seek(0)
                        buffer.truncate(0)

                        converted_image.save(
                            buffer,
                            format=output_format,
                            quality=quality,
                            optimize=True,
                        )

                        optimized_size: int = buffer.tell()

                        if optimized_size <= MAX_CLOUDINARY_SIZE:
                            buffer.seek(0)

                            return FileStorage(
                                stream=buffer,
                                filename=f"optimized.{extension}",
                                content_type=mime_type,
                                content_length=optimized_size,
                            )

                    raise ValueError(
                        "Image is still too large after compression."
                    )

    except (UnidentifiedImageError, OSError, ValueError):
        buffer.close()
        raise

    except Exception:
        buffer.close()
        raise
