"""LineageWriter publishing the outputs to Google Cloud Storage (`gs://bucket[/prefix]`)."""

import tempfile
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Any

from dbt_lineage_hub.application.ports import LineageWriter, ManifestReadError, OutputWriteError
from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph

from .gcs_manifest_reader import GCS_SCHEME, default_client_factory

CONTENT_TYPES = {
    ".json": "application/json",
    ".csv": "text/csv",
    ".html": "text/html",
    ".graphml": "application/xml",
}
DEFAULT_CONTENT_TYPE = "application/octet-stream"


def split_gcs_destination(uri: str) -> tuple[str, str] | None:
    """Returns (bucket, prefix) for gs://bucket[/prefix], None when the bucket is missing."""
    bucket, _, prefix = uri.removeprefix(GCS_SCHEME).partition("/")
    return (bucket, prefix.strip("/")) if bucket else None


class GcsOutputWriter:
    """Renders with the local writers into a temporary directory, then uploads every file.

    Nothing is uploaded when rendering fails.
    """

    def __init__(
        self,
        destination: str,
        local_writers: Callable[[Path], Iterable[LineageWriter]],
        client_factory: Callable[[], Any] = default_client_factory,
    ) -> None:
        self._destination = destination
        self._local_writers = local_writers
        self._client_factory = client_factory

    def write(self, graph: LineageGraph, report: MatchReport) -> None:
        parts = split_gcs_destination(self._destination)
        if parts is None:
            raise OutputWriteError(
                f"{self._destination}: invalid GCS URI (expected gs://bucket[/prefix])"
            )
        bucket, prefix = parts
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for writer in self._local_writers(root):
                writer.write(graph, report)
            self._upload(root, bucket, prefix)

    def _upload(self, root: Path, bucket: str, prefix: str) -> None:
        try:
            client = self._client_factory()
        except ManifestReadError as error:
            raise OutputWriteError(str(error)) from error
        for path in sorted(root.iterdir()):
            name = f"{prefix}/{path.name}" if prefix else path.name
            content_type = CONTENT_TYPES.get(path.suffix, DEFAULT_CONTENT_TYPE)
            try:
                client.bucket(bucket).blob(name).upload_from_string(
                    path.read_bytes(), content_type=content_type
                )
            except Exception as error:  # any client failure becomes an output error
                raise OutputWriteError(
                    f"{GCS_SCHEME}{bucket}/{name}: cannot write output ({_reason(error)})"
                ) from error


def _reason(error: Exception) -> str:
    code = getattr(error, "code", None)
    if code == 403:
        return "access denied"
    if code == 404:
        return "bucket not found"
    return f"{type(error).__name__}: {error}"
