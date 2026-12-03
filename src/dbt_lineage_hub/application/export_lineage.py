from collections.abc import Iterable

from .ports import LineageResult, LineageWriter


class ExportLineage:
    def __init__(self, writers: Iterable[LineageWriter]) -> None:
        self._writers = tuple(writers)

    def execute(self, result: LineageResult) -> None:
        for writer in self._writers:
            writer.write(result.graph, result.report)
