from collections.abc import Iterable
from dataclasses import dataclass

from .edge import Edge, EdgeKind, MatchStatus
from .ids import ProjectId


@dataclass(frozen=True, slots=True)
class ProjectLinks:
    producers: frozenset[ProjectId] = frozenset()
    indirect_producers: frozenset[ProjectId] = frozenset()
    consumers: frozenset[ProjectId] = frozenset()
    indirect_consumers: frozenset[ProjectId] = frozenset()
    pending_producers: frozenset[ProjectId] = frozenset()
    pending_consumers: frozenset[ProjectId] = frozenset()


def _reachable(start: ProjectId, adjacency: dict[ProjectId, set[ProjectId]]) -> set[ProjectId]:
    seen: set[ProjectId] = set()
    stack = list(adjacency.get(start, ()))
    while stack:
        current = stack.pop()
        if current not in seen:
            seen.add(current)
            stack.extend(adjacency.get(current, ()))
    return seen


def build_project_view(
    projects: Iterable[ProjectId], edges: Iterable[Edge]
) -> dict[ProjectId, ProjectLinks]:
    """Producer/consumer projects of each project, from cross-project match edges."""
    downstream: dict[ProjectId, set[ProjectId]] = {}
    upstream: dict[ProjectId, set[ProjectId]] = {}
    pending_down: dict[ProjectId, set[ProjectId]] = {}
    pending_up: dict[ProjectId, set[ProjectId]] = {}
    for edge in edges:
        if edge.kind is not EdgeKind.MATCH or edge.upstream.project == edge.downstream.project:
            continue
        producer, consumer = edge.upstream.project, edge.downstream.project
        if edge.status is MatchStatus.PENDING:
            pending_down.setdefault(producer, set()).add(consumer)
            pending_up.setdefault(consumer, set()).add(producer)
        else:
            downstream.setdefault(producer, set()).add(consumer)
            upstream.setdefault(consumer, set()).add(producer)

    view: dict[ProjectId, ProjectLinks] = {}
    for project in sorted(set(projects)):
        direct_producers = upstream.get(project, set())
        direct_consumers = downstream.get(project, set())
        view[project] = ProjectLinks(
            producers=frozenset(direct_producers),
            indirect_producers=frozenset(
                _reachable(project, upstream) - direct_producers - {project}
            ),
            consumers=frozenset(direct_consumers),
            indirect_consumers=frozenset(
                _reachable(project, downstream) - direct_consumers - {project}
            ),
            pending_producers=frozenset(pending_up.get(project, set())),
            pending_consumers=frozenset(pending_down.get(project, set())),
        )
    return view
