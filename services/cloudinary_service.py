import cloudinary.uploader
from werkzeug.datastructures import FileStorage
from typing import Any

def upload_image(file: FileStorage) -> dict[str, Any]:
    return cloudinary.uploader.upload(
        file,
        folder="qalam-nevis/articles",
        resource_type="image"
    )