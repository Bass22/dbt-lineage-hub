"""ManifestReader on Google Cloud Storage (`gs://bucket/object`), authenticated through ADC."""

from collections.abc import Callable
from typing import Any

from dbt_lineage_hub.application.ports import ManifestReadError
from dbt_lineage_hub.domain.ids import ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage

from .dbt_manifest import ManifestError, parse_manifest

GCS_SCHEME = "gs://"


def split_gcs_uri(uri: str) -> tuple[str, str] | None:
    """Returns (bucket, object) for gs://bucket/object, None when the URI is malformed."""
    bucket, _, name = uri.removeprefix(GCS_SCHEME).partition("/")
    return (bucket, name) if bucket and name else None


def default_client_factory() -> Any:
    try:
        from google.cloud import storage
    except ImportError as error:
        raise ManifestReadError(
            "google-cloud-storage is not installed (pip install dbt-lineage-hub[gcs])"
        ) from error
    return storage.Client()


class GcsManifestReader:
    def __init__(self, client_factory: Callable[[], Any] = default_client_factory) -> None:
        self._client_factory = client_factory
        self._client: Any = None

    def read(self, project: ProjectId, location: str) -> ProjectLineage:
        parts = split_gcs_uri(location)
        if parts is None:
            raise ManifestReadError(f"{location}: invalid GCS URI (expected gs://bucket/object)")
        bucket, name = parts
        try:
            if self._client is None:
                self._client = self._client_factory()
            content = self._client.bucket(bucket).blob(name).download_as_bytes()
        except ManifestReadError:
            raise
        except Exception as error:  # any client failure becomes a manifest error
            raise ManifestReadError(
                f"{location}: cannot read manifest ({_reason(error)})"
            ) from error
        try:
            return parse_manifest(project, content).lineage
        except ManifestError as error:
            raise ManifestReadError(f"{location}: {error}") from error


def _reason(error: Exception) -> str:
    code = getattr(error, "code", None)
    if code == 404:
        return "not found"
    if code == 403:
        return "access denied"
    return f"{type(error).__name__}: {error}"
