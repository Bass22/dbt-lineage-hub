from dataclasses import dataclass
from typing import Protocol

from ..domain.global_lineage import MatchReport
from ..domain.graph import LineageGraph
from ..domain.ids import ProjectId
from ..domain.lineage import ProjectLineage


class ManifestReadError(Exception):
    """A manifest could not be located, read or parsed."""


class OutputWriteError(Exception):
    """Outputs could not be published to their destination."""


class ManifestReader(Protocol):
    def read(self, project: ProjectId, location: str) -> ProjectLineage:
        """Raises ManifestReadError when the manifest is unusable."""
        ...


class LineageWriter(Protocol):
    def write(self, graph: LineageGraph, report: MatchReport) -> None: ...


@dataclass(frozen=True, slots=True)
class LineageResult:
    graph: LineageGraph
    report: MatchReport
