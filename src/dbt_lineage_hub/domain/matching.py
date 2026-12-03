from collections.abc import Iterable, Mapping
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from enum import StrEnum

from .edge import Edge, EdgeKind, MatchMethod, MatchStatus
from .ids import NodeId, ProjectId
from .node import Node, ResourceType
from .producer_index import ProducerIndex

_CANDIDATE_REASON = "same database and table, different schema"


class IssueKind(StrEnum):
    SAME_PROJECT = "same_project"
    AMBIGUOUS = "ambiguous"
    CANDIDATE = "candidate"
    INVALID_OVERRIDE = "invalid_override"
    EXTERNAL = "external"


@dataclass(frozen=True, slots=True)
class MatchIssue:
    kind: IssueKind
    source: NodeId
    producers: tuple[NodeId, ...] = ()
    detail: str = ""

    @property
    def sort_key(self) -> tuple[str, NodeId, tuple[NodeId, ...], str]:
        return (self.kind, self.source, self.producers, self.detail)


@dataclass(frozen=True, slots=True)
class Override:
    source: NodeId
    producer: NodeId
    reason: str


@dataclass(frozen=True, slots=True)
class MatchResult:
    edges: tuple[Edge, ...] = ()
    issues: tuple[MatchIssue, ...] = ()


def _match_edge(
    producer: NodeId, source: NodeId, method: MatchMethod, status: MatchStatus, reason: str
) -> Edge:
    return Edge(producer, source, EdgeKind.MATCH, method, status, reason)


def match_source(
    source: Node, index: ProducerIndex, *, allow_candidate_edge: bool = False
) -> MatchResult:
    """Automatic matching of one source: exact relation first, then partial-key candidate."""
    if source.relation is None:
        return MatchResult(issues=(MatchIssue(IssueKind.EXTERNAL, source.id),))

    exact = index.by_relation(source.relation)
    if len(exact) > 1:
        return MatchResult(
            issues=(MatchIssue(IssueKind.AMBIGUOUS, source.id, tuple(p.id for p in exact)),)
        )
    if exact:
        producer = exact[0]
        if producer.id.project == source.id.project:
            return MatchResult(
                issues=(MatchIssue(IssueKind.SAME_PROJECT, source.id, (producer.id,)),)
            )
        edge = _match_edge(
            producer.id, source.id, MatchMethod.EXACT, MatchStatus.CONFIRMED, "exact relation"
        )
        return MatchResult(edges=(edge,))

    candidates = [
        p
        for p in index.by_partial_key(source.relation.partial_key)
        if p.id.project != source.id.project
    ]
    if len(candidates) > 1:
        return MatchResult(
            issues=(MatchIssue(IssueKind.AMBIGUOUS, source.id, tuple(p.id for p in candidates)),)
        )
    if candidates:
        producer = candidates[0]
        issue = MatchIssue(IssueKind.CANDIDATE, source.id, (producer.id,), _CANDIDATE_REASON)
        if allow_candidate_edge:
            edge = _match_edge(
                producer.id,
                source.id,
                MatchMethod.CANDIDATE,
                MatchStatus.PENDING,
                _CANDIDATE_REASON,
            )
            return MatchResult(edges=(edge,), issues=(issue,))
        return MatchResult(issues=(issue,))

    return MatchResult(issues=(MatchIssue(IssueKind.EXTERNAL, source.id),))


def apply_override(
    override: Override, nodes: Mapping[NodeId, Node], known_projects: AbstractSet[ProjectId]
) -> MatchResult:
    """Validates an override; a valid one yields a configured/confirmed edge."""

    def invalid(detail: str) -> MatchResult:
        issue = MatchIssue(
            IssueKind.INVALID_OVERRIDE, override.source, (override.producer,), detail
        )
        return MatchResult(issues=(issue,))

    for role, node_id in (("source", override.source), ("producer", override.producer)):
        if node_id.project not in known_projects:
            return invalid(f"unknown {role} project {node_id.project}")
    source = nodes.get(override.source)
    if source is None or source.resource_type is not ResourceType.SOURCE:
        return invalid(f"unknown source {override.source.unique_id}")
    producer = nodes.get(override.producer)
    if producer is None or not producer.is_physical_producer:
        return invalid(f"unknown producer {override.producer.unique_id}")
    if producer.id.project == source.id.project:
        return invalid("producer belongs to the source's own project")
    edge = _match_edge(
        producer.id, source.id, MatchMethod.CONFIGURED, MatchStatus.CONFIRMED, override.reason
    )
    return MatchResult(edges=(edge,))


def match_sources(
    nodes: Iterable[Node],
    overrides: Iterable[Override] = (),
    *,
    allow_candidate_edge: bool = False,
) -> MatchResult:
    all_nodes = {node.id: node for node in nodes}
    index = ProducerIndex(all_nodes.values())
    edges: list[Edge] = []
    issues: list[MatchIssue] = []
    overridden: set[NodeId] = set()
    known_projects = {node_id.project for node_id in all_nodes}

    for override in overrides:
        result = apply_override(override, all_nodes, known_projects)
        edges.extend(result.edges)
        issues.extend(result.issues)
        if result.edges:
            overridden.add(override.source)

    for node in sorted(all_nodes.values(), key=lambda n: n.id):
        if node.resource_type is not ResourceType.SOURCE or node.id in overridden:
            continue
        result = match_source(node, index, allow_candidate_edge=allow_candidate_edge)
        edges.extend(result.edges)
        issues.extend(result.issues)

    return MatchResult(tuple(edges), tuple(sorted(issues, key=lambda i: i.sort_key)))
