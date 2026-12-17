"""Settings for the test suite: a deterministic embedder, so no model download."""

from .settings import *  # noqa: F403

EMBEDDING_BACKEND = "hashing"
SEARCH_MIN_SIMILARITY = 0.2
UPLOADS_ENABLED = True
STORAGES = {
    "default": {"BACKEND": "django.core.files.storage.FileSystemStorage"},
    "staticfiles": {"BACKEND": "django.contrib.staticfiles.storage.StaticFilesStorage"},
}
PASSWORD_HASHERS = ["django.contrib.auth.hashers.MD5PasswordHasher"]
