"""ManifestReader choosing the adapter from the location scheme."""

from collections.abc import Callable

from dbt_lineage_hub.application.ports import ManifestReader
from dbt_lineage_hub.domain.ids import ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage

from .gcs import GCS_SCHEME
from .gcs_manifest_reader import GcsManifestReader


class RoutingManifestReader:
    """`gs://` locations go to GCS, anything else to the local reader.

    The GCS reader is built lazily, so local-only configs never touch GCS code.
    """

    def __init__(
        self,
        local: ManifestReader,
        gcs_factory: Callable[[], ManifestReader] = GcsManifestReader,
    ) -> None:
        self._local = local
        self._gcs_factory = gcs_factory
        self._gcs: ManifestReader | None = None

    def read(self, project: ProjectId, location: str) -> ProjectLineage:
        if not location.startswith(GCS_SCHEME):
            return self._local.read(project, location)
        if self._gcs is None:
            self._gcs = self._gcs_factory()
        return self._gcs.read(project, location)
