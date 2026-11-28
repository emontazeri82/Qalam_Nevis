
from pathlib import Path

from PIL import Image
from werkzeug.datastructures import FileStorage

from services.image_optimizer import (
    MAX_CLOUDINARY_SIZE,
    MAX_IMAGE_DIMENSION,
    optimize_image,
)


def test_image_optimizer() -> None:
    image_path: Path = Path("test_images/sample.jpg")

    if not image_path.is_file():
        raise FileNotFoundError(
            f"Test image not found: {image_path}"
        )

    original_size: int = image_path.stat().st_size

    with image_path.open("rb") as image_stream:
        with Image.open(image_stream) as original_image:
            original_dimensions: tuple[int, int] = original_image.size

        image_stream.seek(0)

        uploaded_file: FileStorage = FileStorage(
            stream=image_stream,
            filename=image_path.name,
            content_type="image/jpeg",
        )

        optimized_file: FileStorage = optimize_image(uploaded_file)

        try:
            optimized_file.stream.seek(0)

            with Image.open(optimized_file.stream) as optimized_image:
                optimized_dimensions: tuple[int, int] = optimized_image.size
                optimized_format: str | None = optimized_image.format
                print("Optimized image mode:", optimized_image.mode)
                print("Alpha channel:", "A" in optimized_image.getbands())
                alpha_channel: Image.Image = optimized_image.getchannel("A")

                minimum_alpha: int
                maximum_alpha: int

                minimum_alpha, maximum_alpha = alpha_channel.getextrema()

                print("Minimum alpha:", minimum_alpha)
                print("Maximum alpha:", maximum_alpha)

                assert minimum_alpha < 255, "Transparency was not preserved"

            optimized_file.stream.seek(0, 2)
            optimized_size: int = optimized_file.stream.tell()
            optimized_file.stream.seek(0)

            print("\n--- IMAGE OPTIMIZATION TEST ---")
            print("Original filename:", image_path.name)
            print("Original dimensions:", original_dimensions)
            print("Original size:", original_size, "bytes")

            print("\nOptimized filename:", optimized_file.filename)
            print("Optimized dimensions:", optimized_dimensions)
            print("Optimized format:", optimized_format)
            print("Optimized MIME type:", optimized_file.content_type)
            print("Optimized size:", optimized_size, "bytes")

            reduction: float = (
                (1 - optimized_size / original_size) * 100
                if original_size > 0
                else 0.0
            )

            print(f"Size reduction: {reduction:.2f}%")

            assert max(optimized_dimensions) <= MAX_IMAGE_DIMENSION
            assert optimized_size <= MAX_CLOUDINARY_SIZE
            assert optimized_file.content_length == optimized_size

            expected_format: str = (
                "WEBP"
                if optimized_file.content_type == "image/webp"
                else "JPEG"
            )

            expected_extension: str = (
                ".webp" if expected_format == "WEBP" else ".jpg"
            )

            assert optimized_format == expected_format
            assert optimized_file.filename is not None
            assert optimized_file.filename.endswith(expected_extension)

            print("\nTEST PASSED!")

        finally:
            optimized_file.close()


if __name__ == "__main__":
    test_image_optimizer()
