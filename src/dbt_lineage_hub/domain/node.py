from dataclasses import dataclass
from enum import StrEnum

from .ids import NodeId
from .relation import RelationKey


class ResourceType(StrEnum):
    MODEL = "model"
    SEED = "seed"
    SNAPSHOT = "snapshot"
    SOURCE = "source"


@dataclass(frozen=True, slots=True)
class Node:
    id: NodeId
    resource_type: ResourceType
    name: str
    relation: RelationKey | None = None
    materialized: str | None = None

    @property
    def is_physical_producer(self) -> bool:
        return self.resource_type is not ResourceType.SOURCE and self.materialized != "ephemeral"
