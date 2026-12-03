"""Google Cloud Storage helpers shared by the GCS manifest reader and output writer."""

from typing import Any

GCS_SCHEME = "gs://"


class GcsClientError(Exception):
    """The GCS client cannot be created; each adapter maps it to its own port error."""


def _split(uri: str) -> tuple[str, str] | None:
    bucket, _, path = uri.removeprefix(GCS_SCHEME).partition("/")
    return (bucket, path) if bucket else None


def split_gcs_uri(uri: str) -> tuple[str, str] | None:
    """Returns (bucket, object) for gs://bucket/object, None when the URI is malformed."""
    parts = _split(uri)
    return parts if parts and parts[1] else None


def split_gcs_destination(uri: str) -> tuple[str, str] | None:
    """Returns (bucket, prefix) for gs://bucket[/prefix], None when the bucket is missing."""
    parts = _split(uri)
    return (parts[0], parts[1].strip("/")) if parts else None


def default_client_factory() -> Any:
    try:
        from google.cloud import storage
    except ImportError as error:
        raise GcsClientError(
            "google-cloud-storage is not installed (pip install dbt-lineage-hub[gcs])"
        ) from error
    return storage.Client()


def gcs_error_reason(error: Exception, not_found: str) -> str:
    code = getattr(error, "code", None)
    if code == 404:
        return not_found
    if code == 403:
        return "access denied"
    return f"{type(error).__name__}: {error}"
