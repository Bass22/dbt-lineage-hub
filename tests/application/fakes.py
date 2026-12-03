from dbt_lineage_hub.application.ports import LineageResult, ManifestReadError
from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph
from dbt_lineage_hub.domain.ids import ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage


class InMemoryManifestReader:
    """Maps a location to a ProjectLineage, or to an error message when unreadable."""

    def __init__(self, manifests: dict[str, ProjectLineage | str]) -> None:
        self._manifests = manifests

    def read(self, project: ProjectId, location: str) -> ProjectLineage:
        manifest = self._manifests.get(location)
        if manifest is None:
            raise ManifestReadError(f"{location}: not found")
        if isinstance(manifest, str):
            raise ManifestReadError(manifest)
        return manifest


class RecordingWriter:
    def __init__(self, error: Exception | None = None) -> None:
        self.error = error
        self.calls: list[tuple[LineageGraph, MatchReport]] = []

    def write(self, graph: LineageGraph, report: MatchReport) -> None:
        if self.error is not None:
            raise self.error
        self.calls.append((graph, report))


def empty_result() -> LineageResult:
    return LineageResult(LineageGraph([], []), MatchReport((), {}))
