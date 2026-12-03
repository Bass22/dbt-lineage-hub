from dataclasses import dataclass
from typing import Self

_QUOTES = '`"[]'


class RelationParseError(ValueError):
    pass


@dataclass(frozen=True, order=True, slots=True)
class RelationKey:
    database: str
    schema: str
    identifier: str

    def __post_init__(self) -> None:
        if not (self.database and self.schema and self.identifier):
            raise ValueError("RelationKey segments must not be empty")

    @property
    def partial_key(self) -> tuple[str, str]:
        return (self.database, self.identifier)

    @property
    def dataset(self) -> str:
        return f"{self.database}.{self.schema}"

    def __str__(self) -> str:
        return f"{self.database}.{self.schema}.{self.identifier}"

    @classmethod
    def parse(cls, relation_name: str) -> Self:
        segments = relation_name.translate(str.maketrans("", "", _QUOTES)).split(".")
        if len(segments) != 3 or not all(segments):
            raise RelationParseError(
                f"Expected 'database.schema.identifier', got {relation_name!r}"
            )
        database, schema, identifier = segments
        return cls(database, schema, identifier)
