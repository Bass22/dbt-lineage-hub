from dataclasses import dataclass, replace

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
            lineages, request.overrides, allow_candidate_edge=request.allow_candidate_edge
        )
        report = replace(report, manifest_errors=tuple(sorted(failures, key=_failure_key)))
        return LineageResult(graph, report)


def _failure_key(issue: ManifestIssue) -> tuple[ProjectId, str]:
    return (issue.project, issue.detail)
