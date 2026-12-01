from collections.abc import Iterable
from dataclasses import dataclass

from .graph import LineageGraph
from .ids import ProjectId
from .lineage import ProjectLineage
from .matching import MatchIssue, Override, match_sources
from .project_view import ProjectLinks, build_project_view


@dataclass(frozen=True, slots=True)
class ManifestIssue:
    """A project whose manifest could not be used."""

    project: ProjectId
    detail: str


@dataclass(frozen=True, slots=True)
class MatchReport:
    issues: tuple[MatchIssue, ...]
    project_view: dict[ProjectId, ProjectLinks]
    manifest_errors: tuple[ManifestIssue, ...] = ()


def build_global_lineage(
    projects: Iterable[ProjectLineage],
    overrides: Iterable[Override] = (),
    *,
    allow_candidate_edge: bool = False,
) -> tuple[LineageGraph, MatchReport]:
    lineages = tuple(projects)
    ids = [lineage.project for lineage in lineages]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate project in build_global_lineage input")

    nodes = [node for lineage in lineages for node in lineage.nodes]
    result = match_sources(nodes, overrides, allow_candidate_edge=allow_candidate_edge)
    declared = [edge for lineage in lineages for edge in lineage.edges]
    graph = LineageGraph(nodes, [*declared, *result.edges])
    report = MatchReport(result.issues, build_project_view(ids, result.edges))
    return graph, report
