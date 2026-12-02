"""report.html writer: a self-contained static page."""

from collections.abc import Sequence
from html import escape
from pathlib import Path
from typing import Any

from dbt_lineage_hub.domain.edge import EdgeKind
from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph

from .report_json import build_report_document
from .serialization import write_text

_STYLE = (
    "body{font-family:sans-serif;margin:2em}table{border-collapse:collapse;margin-bottom:1.5em}"
    "th,td{border:1px solid #ccc;padding:4px 8px;text-align:left}th{background:#eee}"
)


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    if not rows:
        return "<p>None.</p>"
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(cell)}</td>" for cell in row) + "</tr>" for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _section(title: str, content: str) -> str:
    return f"<section><h2>{escape(title)}</h2>{content}</section>"


def render_html(graph: LineageGraph, report: MatchReport) -> str:
    doc = build_report_document(graph, report)
    counters: dict[str, Any] = doc["counters"]
    sections = [
        _section(
            "Summary",
            _table(
                ("Counter", "Value"),
                [
                    (name, str(value))
                    for name, value in counters.items()
                    if not isinstance(value, dict)
                ],
            ),
        ),
        _section(
            "Manifest errors",
            _table(
                ("Project", "Detail"),
                [(e["project"], e["detail"]) for e in doc["manifest_errors"]],
            ),
        ),
    ]
    for key, title in (
        ("unresolved_sources", "Unresolved sources"),
        ("collisions", "Collisions"),
        ("candidates", "Candidates"),
        ("same_project", "Same-project sources"),
        ("invalid_overrides", "Invalid overrides"),
    ):
        rows = [(i["source"], ", ".join(i["producers"]), i["detail"]) for i in doc[key]]
        sections.append(_section(title, _table(("Source", "Producers", "Detail"), rows)))

    match_rows = [
        (
            str(e.upstream),
            str(e.downstream),
            str(e.method),
            str(e.status),
            e.reason or "",
        )
        for e in graph.edges
        if e.kind is EdgeKind.MATCH
    ]
    sections.append(
        _section(
            "Match edges",
            _table(("Producer", "Source", "Method", "Status", "Reason"), match_rows),
        )
    )
    view_rows = [
        (
            project,
            ", ".join(links["producers"] + links["indirect_producers"]),
            ", ".join(links["consumers"] + links["indirect_consumers"]),
            ", ".join(links["pending_producers"] + links["pending_consumers"]),
        )
        for project, links in doc["project_view"].items()
    ]
    sections.append(
        _section(
            "Project view",
            _table(("Project", "Producers", "Consumers", "Pending"), view_rows),
        )
    )
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        f"<title>dbt lineage report</title><style>{_STYLE}</style></head><body>"
        "<h1>dbt lineage report</h1>" + "".join(sections) + "</body></html>\n"
    )


class ReportHtmlWriter:
    def __init__(self, path: Path) -> None:
        self._path = path

    def write(self, graph: LineageGraph, report: MatchReport) -> None:
        write_text(self._path, render_html(graph, report))
