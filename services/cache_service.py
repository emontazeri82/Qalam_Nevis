from models.extensions import cache


def invalidate_public_cache() -> None:
    cache.clear()