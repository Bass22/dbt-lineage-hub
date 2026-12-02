"""ManifestReader on the local file system."""

from pathlib import Path

from dbt_lineage_hub.application.ports import ManifestReadError
from dbt_lineage_hub.domain.ids import ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage

from .dbt_manifest import ManifestError, parse_manifest


class LocalManifestReader:
    def __init__(self, base_dir: Path | None = None) -> None:
        self._base_dir = base_dir

    def read(self, project: ProjectId, location: str) -> ProjectLineage:
        path = Path(location)
        if self._base_dir is not None and not path.is_absolute():
            path = self._base_dir / path
        try:
            content = path.read_bytes()
        except OSError as error:
            raise ManifestReadError(
                f"{location}: cannot read manifest ({error.strerror})"
            ) from error
        try:
            return parse_manifest(project, content).lineage
        except ManifestError as error:
            raise ManifestReadError(f"{location}: {error}") from error
