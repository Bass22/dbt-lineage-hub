from dataclasses import dataclass

from ..domain.global_lineage import ManifestIssue, build_global_lineage
from ..domain.ids import ProjectId
from ..domain.lineage import ProjectLineage
from ..domain.matching import Override
from .ports import LineageResult, ManifestReader, ManifestReadError


@dataclass(frozen=True, slots=True)
class ProjectSource:
    project: ProjectId
    manifest: str


@dataclass(frozen=True, slots=True)
class BuildRequest:
    projects: tuple[ProjectSource, ...]
    overrides: tuple[Override, ...] = ()
    allow_candidate_edge: bool = False


class BuildLineage:
    def __init__(self, reader: ManifestReader) -> None:
        self._reader = reader

    def execute(self, request: BuildRequest) -> LineageResult:
        lineages: list[ProjectLineage] = []
        failures: list[ManifestIssue] = []
        for source in request.projects:
            try:
                lineages.append(self._reader.read(source.project, source.manifest))
            except ManifestReadError as error:
                failures.append(ManifestIssue(source.project, str(error)))

        graph, report = build_global_lineage(
            lineages,
            request.overrides,
            allow_candidate_edge=request.allow_candidate_edge,
            manifest_errors=failures,
        )
        return LineageResult(graph, report)
