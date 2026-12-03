from dataclasses import dataclass
from enum import StrEnum

from .ids import NodeId


class EdgeKind(StrEnum):
    DECLARED = "declared"
    MATCH = "match"


class MatchMethod(StrEnum):
    EXACT = "exact"
    CONFIGURED = "configured"
    CANDIDATE = "candidate"


class MatchStatus(StrEnum):
    CONFIRMED = "confirmed"
    PENDING = "pending"


@dataclass(frozen=True, slots=True)
class Edge:
    upstream: NodeId
    downstream: NodeId
    kind: EdgeKind
    method: MatchMethod | None = None
    status: MatchStatus | None = None
    reason: str | None = None

    def __post_init__(self) -> None:
        match_fields = (self.method, self.status)
        if self.kind is EdgeKind.DECLARED:
            if self.method is not None or self.status is not None or self.reason is not None:
                raise ValueError("A declared edge cannot have method, status or reason")
        elif self.method is None or self.status is None:
            raise ValueError(f"A match edge requires method and status, got {match_fields}")

    @property
    def is_match(self) -> bool:
        return self.kind is EdgeKind.MATCH

    @property
    def is_pending(self) -> bool:
        return self.status is MatchStatus.PENDING

    @property
    def method_value(self) -> str | None:
        return self.method.value if self.method else None

    @property
    def sort_key(self) -> tuple[NodeId, NodeId, str, str, str, str]:
        return (
            self.upstream,
            self.downstream,
            self.kind,
            self.method or "",
            self.status or "",
            self.reason or "",
        )
