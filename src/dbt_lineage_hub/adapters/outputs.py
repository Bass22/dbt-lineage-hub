"""The output files, one renderer each, and the writers publishing them."""

from collections.abc import Callable, Mapping
from pathlib import Path

from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph

from .edges_csv import render_edges_csv
from .graph_json import render_graph_json
from .graph_view_html import render_view
from .graphml import render_graphml
from .report_html import render_html
from .report_json import render_report_json
from .serialization import write_text

Renderer = Callable[[LineageGraph, MatchReport], str]

RENDERERS: Mapping[str, Renderer] = {
    "graph.json": render_graph_json,
    "report.json": render_report_json,
    "edges.csv": render_edges_csv,
    "graph.graphml": render_graphml,
    "report.html": render_html,
    "graph_view.html": lambda graph, report: render_view(graph),
}


def render_outputs(
    graph: LineageGraph, report: MatchReport, renderers: Mapping[str, Renderer] = RENDERERS
) -> dict[str, str]:
    """Every file, rendered before anything is published."""
    return {name: render(graph, report) for name, render in sorted(renderers.items())}


class LocalOutputWriter:
    def __init__(self, out: Path, renderers: Mapping[str, Renderer] = RENDERERS) -> None:
        self._out = out
        self._renderers = renderers

    def write(self, graph: LineageGraph, report: MatchReport) -> None:
        for name, content in render_outputs(graph, report, self._renderers).items():
            write_text(self._out / name, content)
