from collections import Counter
from collections.abc import Iterable
from dataclasses import dataclass

from .edge import Edge
from .ids import ProjectId
from .node import Node


@dataclass(frozen=True, slots=True)
class ProjectLineage:
    project: ProjectId
    nodes: tuple[Node, ...]
    edges: tuple[Edge, ...]

    def __init__(self, project: ProjectId, nodes: Iterable[Node], edges: Iterable[Edge]) -> None:
        node_tuple = tuple(nodes)
        edge_tuple = tuple(edges)

        counts = Counter(node.id for node in node_tuple)
        duplicates = sorted(i for i, count in counts.items() if count > 1)
        if duplicates:
            raise ValueError(f"Duplicate node ids in project {project}: {duplicates}")
        known = set(counts)
        for edge in edge_tuple:
            for endpoint in (edge.upstream, edge.downstream):
                if endpoint not in known:
                    raise ValueError(f"Edge references unknown node {endpoint}")

        object.__setattr__(self, "project", project)
        object.__setattr__(self, "nodes", node_tuple)
        object.__setattr__(self, "edges", edge_tuple)
