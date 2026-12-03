from collections.abc import Iterable
from dataclasses import dataclass

from .cycles import node_cycles, project_cycles
from .graph import LineageGraph
from .ids import NodeId, ProjectId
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
    project_cycles: tuple[tuple[ProjectId, ...], ...] = ()
    node_cycles: tuple[tuple[NodeId, ...], ...] = ()


def build_global_lineage(
    projects: Iterable[ProjectLineage],
    overrides: Iterable[Override] = (),
    *,
    allow_candidate_edge: bool = False,
    manifest_errors: Iterable[ManifestIssue] = (),
) -> tuple[LineageGraph, MatchReport]:
    lineages = tuple(projects)
    ids = [lineage.project for lineage in lineages]
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate project in build_global_lineage input")

    nodes = [node for lineage in lineages for node in lineage.nodes]
    result = match_sources(nodes, overrides, allow_candidate_edge=allow_candidate_edge)
    declared = [edge for lineage in lineages for edge in lineage.edges]
    graph = LineageGraph(nodes, [*declared, *result.edges])
    report = MatchReport(
        result.issues,
        build_project_view(ids, result.edges),
        manifest_errors=tuple(sorted(manifest_errors, key=lambda e: (e.project, e.detail))),
        project_cycles=project_cycles(result.edges),
        node_cycles=node_cycles(graph.edges),
    )
    return graph, report
