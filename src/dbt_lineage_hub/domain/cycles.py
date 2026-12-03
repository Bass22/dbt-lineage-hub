from collections.abc import Iterable
from typing import Any, Protocol

from .edge import Edge
from .ids import NodeId, ProjectId


class Sortable(Protocol):
    def __lt__(self, other: Any, /) -> bool: ...


def find_cycles[T: Sortable](edges: Iterable[tuple[T, T]]) -> tuple[tuple[T, ...], ...]:
    """Strongly connected components that contain a cycle, sorted (Tarjan, iterative)."""
    adjacency: dict[T, list[T]] = {}
    self_loops: set[T] = set()
    for upstream, downstream in edges:
        adjacency.setdefault(upstream, []).append(downstream)
        adjacency.setdefault(downstream, [])
        if upstream == downstream:
            self_loops.add(upstream)
    for neighbors in adjacency.values():
        neighbors.sort()

    index: dict[T, int] = {}
    low: dict[T, int] = {}
    on_stack: set[T] = set()
    stack: list[T] = []
    components: list[tuple[T, ...]] = []

    for root in sorted(adjacency):
        if root in index:
            continue
        index[root] = low[root] = len(index)
        stack.append(root)
        on_stack.add(root)
        work = [(root, iter(adjacency[root]))]
        while work:
            node, targets = work[-1]
            advanced = False
            for target in targets:
                if target not in index:
                    index[target] = low[target] = len(index)
                    stack.append(target)
                    on_stack.add(target)
                    work.append((target, iter(adjacency[target])))
                    advanced = True
                    break
                if target in on_stack:
                    low[node] = min(low[node], index[target])
            if advanced:
                continue
            work.pop()
            if work:
                parent = work[-1][0]
                low[parent] = min(low[parent], low[node])
            if low[node] == index[node]:
                members = []
                while True:
                    member = stack.pop()
                    on_stack.discard(member)
                    members.append(member)
                    if member == node:
                        break
                if len(members) > 1 or node in self_loops:
                    components.append(tuple(sorted(members)))
    return tuple(sorted(components))


def _not_pending(edges: Iterable[Edge]) -> list[Edge]:
    """Declared edges (no status) and confirmed matches."""
    return [e for e in edges if not e.is_pending]


def project_cycles(edges: Iterable[Edge]) -> tuple[tuple[ProjectId, ...], ...]:
    """Projects that depend on each other through confirmed cross-project match edges."""
    return find_cycles(
        (e.upstream.project, e.downstream.project)
        for e in _not_pending(edges)
        if e.is_match and e.upstream.project != e.downstream.project
    )


def node_cycles(edges: Iterable[Edge]) -> tuple[tuple[NodeId, ...], ...]:
    """Nodes in a cycle, over declared and confirmed match edges."""
    return find_cycles((e.upstream, e.downstream) for e in _not_pending(edges))
