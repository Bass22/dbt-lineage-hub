from collections.abc import Iterable

from .node import Node
from .relation import RelationKey


class ProducerIndex:
    """Physical producers (non-source, non-ephemeral, with a relation) indexed by relation."""

    def __init__(self, nodes: Iterable[Node]) -> None:
        self._by_relation: dict[RelationKey, list[Node]] = {}
        self._by_partial: dict[tuple[str, str], list[Node]] = {}
        for node in sorted(nodes, key=lambda n: n.id):
            if node.relation is None or not node.is_physical_producer:
                continue
            self._by_relation.setdefault(node.relation, []).append(node)
            self._by_partial.setdefault(node.relation.partial_key, []).append(node)

    def by_relation(self, key: RelationKey) -> tuple[Node, ...]:
        return tuple(self._by_relation.get(key, ()))

    def by_partial_key(self, partial_key: tuple[str, str]) -> tuple[Node, ...]:
        return tuple(self._by_partial.get(partial_key, ()))
