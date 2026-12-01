from collections.abc import Iterable
from dataclasses import dataclass

from .edge import Edge
from .node import Node


@dataclass(frozen=True, slots=True)
class LineageGraph:
    nodes: tuple[Node, ...]
    edges: tuple[Edge, ...]

    def __init__(self, nodes: Iterable[Node], edges: Iterable[Edge]) -> None:
        by_id = {node.id: node for node in nodes}
        unique_edges = {edge.sort_key: edge for edge in edges}
        object.__setattr__(self, "nodes", tuple(by_id[i] for i in sorted(by_id)))
        object.__setattr__(self, "edges", tuple(unique_edges[k] for k in sorted(unique_edges)))
