from dataclasses import dataclass


@dataclass(frozen=True, order=True, slots=True)
class ProjectId:
    value: str

    def __post_init__(self) -> None:
        if not self.value.strip():
            raise ValueError("ProjectId must not be empty")

    def __str__(self) -> str:
        return self.value


@dataclass(frozen=True, order=True, slots=True)
class NodeId:
    project: ProjectId
    unique_id: str

    def __post_init__(self) -> None:
        if not self.unique_id.strip():
            raise ValueError("NodeId unique_id must not be empty")

    def __str__(self) -> str:
        return f"{self.project}:{self.unique_id}"
