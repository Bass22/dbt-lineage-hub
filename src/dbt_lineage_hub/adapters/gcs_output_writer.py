"""LineageWriter publishing the outputs to Google Cloud Storage (`gs://bucket[/prefix]`)."""

from collections.abc import Callable, Mapping
from pathlib import PurePosixPath
from typing import Any

from dbt_lineage_hub.application.ports import OutputWriteError
from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph

from .gcs import (
    GCS_SCHEME,
    GcsClientError,
    default_client_factory,
    gcs_error_reason,
    split_gcs_destination,
)
from .outputs import RENDERERS, Renderer, render_outputs

CONTENT_TYPES = {
    ".json": "application/json",
    ".csv": "text/csv",
    ".html": "text/html",
    ".graphml": "application/xml",
}
DEFAULT_CONTENT_TYPE = "application/octet-stream"


class GcsOutputWriter:
    """Renders every output, then uploads them: nothing is uploaded when rendering fails."""

    def __init__(
        self,
        destination: str,
        client_factory: Callable[[], Any] = default_client_factory,
        renderers: Mapping[str, Renderer] = RENDERERS,
    ) -> None:
        self._destination = destination
        self._client_factory = client_factory
        self._renderers = renderers

    def write(self, graph: LineageGraph, report: MatchReport) -> None:
        parts = split_gcs_destination(self._destination)
        if parts is None:
            raise OutputWriteError(
                f"{self._destination}: invalid GCS URI (expected gs://bucket[/prefix])"
            )
        bucket, prefix = parts
        outputs = render_outputs(graph, report, self._renderers)
        try:
            client = self._client_factory()
        except GcsClientError as error:
            raise OutputWriteError(str(error)) from error
        for file_name, content in outputs.items():
            name = f"{prefix}/{file_name}" if prefix else file_name
            content_type = CONTENT_TYPES.get(PurePosixPath(file_name).suffix, DEFAULT_CONTENT_TYPE)
            try:
                client.bucket(bucket).blob(name).upload_from_string(
                    content.encode("utf-8"), content_type=content_type
                )
            except Exception as error:  # any client failure becomes an output error
                reason = gcs_error_reason(error, "bucket not found")
                raise OutputWriteError(
                    f"{GCS_SCHEME}{bucket}/{name}: cannot write output ({reason})"
                ) from error
