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
    ".help{color:#555;margin:.2em 0 .8em}dt{font-weight:bold}dd{margin:0 0 .4em 1.5em}"
)

_HELP = {
    "summary": "Totals of this build: projects, nodes, links and issues per category.",
    "manifest_errors": "Manifests that could not be read; other projects are still processed.",
    "project_cycles": "Projects depending on each other through confirmed cross-project links.",
    "node_cycles": "Groups of nodes depending on each other (declared and confirmed links).",
    "unresolved_sources": "Sources with no producer in any project: external or missing project.",
    "collisions": "Sources matching several producers; no link until an override picks one.",
    "candidates": (
        "Unique match on database and table name only (e.g. different schema); not exact."
    ),
    "same_project": "Sources reading their own project's relation; not linked, to avoid cycles.",
    "invalid_overrides": "Overrides pointing to an unknown source, project or producer; ignored.",
    "match_edges": "Cross-project links between a producer and a source, and how each was made.",
    "project_view": "Per project: direct and indirect producers and consumers, and pending links.",
}

_GLOSSARY = (
    ("exact", "The full rendered relation (database, schema, table) is identical."),
    ("configured", "Link declared by an override in the configuration."),
    ("candidate", "Link proposed on database and table name only, to be validated."),
    ("confirmed", "Link considered valid (exact or configured)."),
    ("pending", "Link not yet validated (candidate)."),
)


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    if not rows:
        return "<p>None.</p>"
    head = "".join(f"<th>{escape(h)}</th>" for h in headers)
    body = "".join(
        "<tr>" + "".join(f"<td>{escape(cell)}</td>" for cell in row) + "</tr>" for row in rows
    )
    return f"<table><thead><tr>{head}</tr></thead><tbody>{body}</tbody></table>"


def _section(key: str, title: str, content: str) -> str:
    help_text = f'<p class="help">{escape(_HELP[key])}</p>'
    return f"<section><h2>{escape(title)}</h2>{help_text}{content}</section>"


def _glossary() -> str:
    items = "".join(f"<dt>{term}</dt><dd>{escape(text)}</dd>" for term, text in _GLOSSARY)
    return f"<section><h2>Glossary</h2><dl>{items}</dl></section>"


def render_html(graph: LineageGraph, report: MatchReport) -> str:
    doc = build_report_document(graph, report)
    counters: dict[str, Any] = doc["counters"]
    sections = [
        _section(
            "summary",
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
            "manifest_errors",
            "Manifest errors",
            _table(
                ("Project", "Detail"),
                [(e["project"], e["detail"]) for e in doc["manifest_errors"]],
            ),
        ),
    ]
    for key, title in (
        ("project_cycles", "Project cycles"),
        ("node_cycles", "Node cycles"),
    ):
        cycle_rows = [(", ".join(cycle),) for cycle in doc[key]]
        sections.append(_section(key, title, _table(("Members",), cycle_rows)))
    for key, title in (
        ("unresolved_sources", "Unresolved sources"),
        ("collisions", "Collisions"),
        ("candidates", "Candidates"),
        ("same_project", "Same-project sources"),
        ("invalid_overrides", "Invalid overrides"),
    ):
        rows = [(i["source"], ", ".join(i["producers"]), i["detail"]) for i in doc[key]]
        sections.append(_section(key, title, _table(("Source", "Producers", "Detail"), rows)))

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
            "match_edges",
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
            "project_view",
            "Project view",
            _table(("Project", "Producers", "Consumers", "Pending"), view_rows),
        )
    )
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        f"<title>dbt lineage report</title><style>{_STYLE}</style></head><body>"
        "<h1>dbt lineage report</h1>" + _glossary() + "".join(sections) + "</body></html>\n"
    )


class ReportHtmlWriter:
    def __init__(self, path: Path) -> None:
        self._path = path

    def write(self, graph: LineageGraph, report: MatchReport) -> None:
        write_text(self._path, render_html(graph, report))
