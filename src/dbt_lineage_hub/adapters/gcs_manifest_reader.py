"""ManifestReader on Google Cloud Storage (`gs://bucket/object`), authenticated through ADC."""

from collections.abc import Callable
from typing import Any

from dbt_lineage_hub.application.ports import ManifestReadError
from dbt_lineage_hub.domain.ids import ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage

from .gcs import GcsClientError, default_client_factory, gcs_error_reason, split_gcs_uri
from .manifest_parsing import parse_located_manifest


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
        except GcsClientError as error:
            raise ManifestReadError(str(error)) from error
        except Exception as error:  # any client failure becomes a manifest error
            reason = gcs_error_reason(error, "not found")
            raise ManifestReadError(f"{location}: cannot read manifest ({reason})") from error
        return parse_located_manifest(project, location, content)
