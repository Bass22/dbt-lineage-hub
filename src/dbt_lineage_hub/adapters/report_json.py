"""report.json writer."""

import json
from collections import Counter
from typing import Any

from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph
from dbt_lineage_hub.domain.ids import ProjectId
from dbt_lineage_hub.domain.matching import MatchIssue
from dbt_lineage_hub.domain.node import ResourceType
from dbt_lineage_hub.domain.project_view import ProjectLinks

from .report_sections import ISSUE_SECTIONS
from .serialization import FORMAT_VERSION


def build_report_document(graph: LineageGraph, report: MatchReport) -> dict[str, Any]:
    document: dict[str, Any] = {
        "format_version": FORMAT_VERSION,
        "manifest_errors": [
            {"project": error.project.value, "detail": error.detail}
            for error in report.manifest_errors
        ],
    }
    for section in ISSUE_SECTIONS:
        document[section.key] = [_issue(i) for i in report.issues if i.kind is section.issue_kind]

    document["project_cycles"] = [[p.value for p in cycle] for cycle in report.project_cycles]
    document["node_cycles"] = [[str(n) for n in cycle] for cycle in report.node_cycles]

    match_edges = [e for e in graph.edges if e.is_match]
    methods = Counter(str(e.method) for e in match_edges)
    statuses = Counter(str(e.status) for e in match_edges)
    document["counters"] = {
        "projects": len(report.project_view),
        "nodes": len(graph.nodes),
        "sources": sum(n.resource_type is ResourceType.SOURCE for n in graph.nodes),
        "edges": len(graph.edges),
        "match_edges": len(match_edges),
        "match_methods": dict(sorted(methods.items())),
        "match_statuses": dict(sorted(statuses.items())),
        "manifest_errors": len(report.manifest_errors),
        "project_cycles": len(report.project_cycles),
        "node_cycles": len(report.node_cycles),
        **{section.key: len(document[section.key]) for section in ISSUE_SECTIONS},
    }
    document["project_view"] = {
        project.value: _links(links) for project, links in sorted(report.project_view.items())
    }
    return document


def _issue(issue: MatchIssue) -> dict[str, Any]:
    return {
        "source": str(issue.source),
        "producers": [str(p) for p in issue.producers],
        "detail": issue.detail,
    }


def _names(projects: frozenset[ProjectId]) -> list[str]:
    return sorted(p.value for p in projects)


def _links(links: ProjectLinks) -> dict[str, list[str]]:
    return {
        "producers": _names(links.producers),
        "indirect_producers": _names(links.indirect_producers),
        "consumers": _names(links.consumers),
        "indirect_consumers": _names(links.indirect_consumers),
        "pending_producers": _names(links.pending_producers),
        "pending_consumers": _names(links.pending_consumers),
    }


def render_report_json(graph: LineageGraph, report: MatchReport) -> str:
    document = build_report_document(graph, report)
    return json.dumps(document, indent=2, sort_keys=True) + "\n"
