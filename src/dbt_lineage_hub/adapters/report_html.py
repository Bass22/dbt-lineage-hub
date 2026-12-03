"""report.html writer: a self-contained static page."""

from collections.abc import Mapping, Sequence
from html import escape
from pathlib import Path
from typing import Any

from dbt_lineage_hub.domain.edge import EdgeKind
from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph

from .report_json import build_report_document
from .serialization import write_text

_STYLE = """
:root{--bg:#f5f6f8;--card:#fff;--line:#e2e5ea;--text:#1c2330;--muted:#5b6472;--accent:#2f5bd8}
*{box-sizing:border-box}
html{scroll-behavior:smooth}
body{margin:0;background:var(--bg);color:var(--text);
font:14px/1.5 system-ui,-apple-system,"Segoe UI",sans-serif}
header,.layout{max-width:1240px;margin:0 auto;padding:0 24px}
header{display:flex;flex-wrap:wrap;align-items:center;gap:8px 16px;padding-top:28px;
padding-bottom:20px}
h1{margin:0;font-size:22px}
.status{display:flex;flex-wrap:wrap;gap:6px;margin:0}
.layout{display:grid;grid-template-columns:210px minmax(0,1fr);gap:28px;padding-bottom:56px}
nav{position:sticky;top:16px;align-self:start;display:flex;flex-direction:column;gap:2px}
nav a{display:flex;justify-content:space-between;align-items:center;gap:8px;padding:5px 10px;
border-radius:6px;color:var(--muted);text-decoration:none}
nav a:hover{background:#e8ebf0;color:var(--text)}
section{margin-bottom:16px;padding:18px 20px;background:var(--card);border:1px solid var(--line);
border-radius:10px;scroll-margin-top:16px}
section:target{border-color:var(--accent);box-shadow:0 0 0 3px rgba(47,91,216,.12)}
section>.count{float:right;margin-top:3px}
h2{margin:0;font-size:16px}
.help{margin:2px 0 14px;color:var(--muted);font-size:13px}
.stats{display:grid;grid-template-columns:repeat(auto-fit,minmax(96px,1fr));gap:10px}
.stats+.stats{grid-template-columns:repeat(4,minmax(0,1fr));margin-top:10px}
.stat{display:block;padding:10px 12px;border:1px solid var(--line);border-radius:8px;
background:#fafbfc;color:inherit;text-decoration:none}
.stat b{display:block;font-size:22px;line-height:1.25;font-variant-numeric:tabular-nums}
.stat span{color:var(--muted);font-size:12px}
a.stat{transition:border-color .15s,box-shadow .15s}
a.stat:hover{border-color:var(--accent);box-shadow:0 1px 4px rgba(16,24,40,.08)}
.scroll{overflow-x:auto}
table{border-collapse:collapse;width:100%;font-size:13px}
th,td{padding:7px 10px;text-align:left;vertical-align:top;border-bottom:1px solid var(--line)}
th{background:#fafbfc;color:var(--muted);font-size:12px;white-space:nowrap}
tbody tr:last-child td{border-bottom:0}
tbody tr:hover{background:#f8f9fb}
code{display:block;font:12px/1.6 ui-monospace,SFMono-Regular,Consolas,monospace;
overflow-wrap:break-word}
.none{margin:0;color:var(--muted)}
.none::before{content:"\\2713";margin-right:6px;color:#15803d}
.badge,.count,.chip{display:inline-block;padding:1px 8px;border-radius:999px;font-size:12px;
font-weight:600;line-height:18px;white-space:nowrap}
.count{background:#eceef2;color:var(--muted);font-variant-numeric:tabular-nums}
.chip{margin:1px 4px 1px 0;background:#eef1f5;font-weight:500}
.chip.indirect{padding:0 7px;border:1px dashed #b3bac6;background:none}
.ok,.exact,.confirmed{background:#e6f5ea;color:#166534}
.warn,.candidate,.pending{background:#fdf1dc;color:#8a4b08}
.err{background:#fde8e8;color:#b42318}
.configured{background:#f0e9fd;color:#5b21b6}
.stat.err{border-color:#f1c0c0}
.stat.warn{border-color:#efd29a}
.zero{background:none;color:#99a1ad}
.stat.zero{background:#fafbfc}
.stat.zero b{color:#99a1ad}
dl{display:grid;grid-template-columns:max-content 1fr;gap:6px 16px;margin:12px 0 0}
dt{font:600 12px/1.75 ui-monospace,SFMono-Regular,Consolas,monospace}
dd{margin:0;color:var(--muted)}
@media(max-width:860px){.layout{grid-template-columns:minmax(0,1fr);gap:14px}
nav{position:static;flex-direction:row;flex-wrap:wrap;gap:6px}
nav a{border:1px solid var(--line);background:var(--card)}}
@media(max-width:560px){.stats+.stats{grid-template-columns:repeat(2,minmax(0,1fr))}}
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}a.stat{transition:none}}
@media print{body{background:#fff}nav{display:none}.layout{display:block}
section{break-inside:avoid}}
"""

# Sections in display order (also the order of the navigation).
_TITLES = {
    "summary": "Summary",
    "manifest_errors": "Manifest errors",
    "project_cycles": "Project cycles",
    "node_cycles": "Node cycles",
    "unresolved_sources": "Unresolved sources",
    "collisions": "Collisions",
    "candidates": "Candidates",
    "same_project": "Same-project sources",
    "invalid_overrides": "Invalid overrides",
    "match_edges": "Match edges",
    "project_view": "Project view",
}

# What a non-empty section calls for: a fix ("err") or a review ("warn"); others are informational.
_SEVERITY = {
    "manifest_errors": "err",
    "invalid_overrides": "err",
    "project_cycles": "warn",
    "node_cycles": "warn",
    "collisions": "warn",
    "candidates": "warn",
}
_STATUS_LABELS = (("err", "to fix"), ("warn", "to review"))

_TOTALS = (
    ("projects", "Projects"),
    ("nodes", "Nodes"),
    ("sources", "Sources"),
    ("edges", "Edges"),
    ("match_edges", "Match edges"),
)
_LINK_SECTIONS = ("match_edges", "project_view")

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
    "project_view": (
        "Per project: direct and indirect (dashed) producers and consumers, and pending links."
    ),
}

_GLOSSARY = (
    ("exact", "The full rendered relation (database, schema, table) is identical."),
    ("configured", "Link declared by an override in the configuration."),
    ("candidate", "Link proposed on database and table name only, to be validated."),
    ("confirmed", "Link considered valid (exact or configured)."),
    ("pending", "Link not yet validated (candidate)."),
)


def _code(value: str) -> str:
    """An identifier in monospace, allowed to wrap after its `:` and `.` separators only."""
    breakable = escape(value).replace(":", ":<wbr>").replace(".", ".<wbr>")
    return f"<code>{breakable}</code>"


def _codes(values: Sequence[str]) -> str:
    return "".join(_code(value) for value in values)


def _chips(direct: Sequence[str], indirect: Sequence[str] = ()) -> str:
    return "".join(f'<span class="chip">{escape(name)}</span>' for name in direct) + "".join(
        f'<span class="chip indirect" title="indirect">{escape(name)}</span>' for name in indirect
    )


def _badge(value: str) -> str:
    return f'<span class="badge {escape(value)}">{escape(value)}</span>'


def _tone(key: str, entries: int) -> str:
    """CSS class of a counter: muted when zero, colored when the section calls for an action."""
    if entries == 0:
        return " zero"
    return f" {_SEVERITY[key]}" if key in _SEVERITY else ""


def _count(key: str, entries: int) -> str:
    return f'<span class="count{_tone(key, entries)}">{entries}</span>'


def _table(headers: Sequence[str], rows: Sequence[Sequence[str]]) -> str:
    """`rows` hold rendered HTML cells; a column that is empty on every row is dropped."""
    if not rows:
        return '<p class="none">None.</p>'
    kept = [i for i in range(len(headers)) if any(row[i] for row in rows)]
    head = "".join(f"<th>{escape(headers[i])}</th>" for i in kept)
    body = "".join("<tr>" + "".join(f"<td>{row[i]}</td>" for i in kept) + "</tr>" for row in rows)
    return (
        f'<div class="scroll"><table><thead><tr>{head}</tr></thead>'
        f"<tbody>{body}</tbody></table></div>"
    )


def _section(key: str, content: str, entries: int | None = None) -> str:
    count = "" if entries is None else _count(key, entries)
    return (
        f'<section id="{key}">{count}<h2>{escape(_TITLES[key])}</h2>'
        f'<p class="help">{escape(_HELP[key])}</p>{content}</section>'
    )


def _glossary() -> str:
    items = "".join(f"<dt>{term}</dt><dd>{escape(text)}</dd>" for term, text in _GLOSSARY)
    return f'<section id="glossary"><h2>Glossary</h2><dl>{items}</dl></section>'


def _tables(graph: LineageGraph, doc: Mapping[str, Any]) -> dict[str, tuple[str, int]]:
    """Rendered table and number of entries of each section, in display order."""
    rows: dict[str, tuple[Sequence[str], list[tuple[str, ...]]]] = {
        "manifest_errors": (
            ("Project", "Detail"),
            [(escape(e["project"]), escape(e["detail"])) for e in doc["manifest_errors"]],
        ),
        "project_cycles": (("Members",), [(_chips(cycle),) for cycle in doc["project_cycles"]]),
        "node_cycles": (("Members",), [(_codes(cycle),) for cycle in doc["node_cycles"]]),
    }
    for key in (
        "unresolved_sources",
        "collisions",
        "candidates",
        "same_project",
        "invalid_overrides",
    ):
        rows[key] = (
            ("Source", "Producers", "Detail"),
            [
                (_codes([i["source"]]), _codes(i["producers"]), escape(i["detail"]))
                for i in doc[key]
            ],
        )
    rows["match_edges"] = (
        ("Producer", "Source", "Method", "Status", "Reason"),
        [
            (
                _codes([str(e.upstream)]),
                _codes([str(e.downstream)]),
                _badge(str(e.method)),
                _badge(str(e.status)),
                escape(e.reason or ""),
            )
            for e in graph.edges
            if e.kind is EdgeKind.MATCH
        ],
    )
    rows["project_view"] = (
        ("Project", "Producers", "Consumers", "Pending"),
        [
            (
                f"<strong>{escape(project)}</strong>",
                _chips(links["producers"], links["indirect_producers"]),
                _chips(links["consumers"], links["indirect_consumers"]),
                _chips(links["pending_producers"] + links["pending_consumers"]),
            )
            for project, links in doc["project_view"].items()
        ],
    )
    return {key: (_table(headers, body), len(body)) for key, (headers, body) in rows.items()}


def _summary(counters: Mapping[str, Any], counts: Mapping[str, int]) -> str:
    totals = "".join(
        f'<div class="stat"><b>{counters[key]}</b><span>{label}</span></div>'
        for key, label in _TOTALS
    )
    issues = "".join(
        f'<a class="stat{_tone(key, entries)}" href="#{key}"><b>{entries}</b>'
        f"<span>{escape(_TITLES[key])}</span></a>"
        for key, entries in counts.items()
        if key not in _LINK_SECTIONS
    )
    return f'<div class="stats">{totals}</div><div class="stats">{issues}</div>'


def _status(counts: Mapping[str, int]) -> str:
    badges = []
    for severity, label in _STATUS_LABELS:
        total = sum(n for key, n in counts.items() if _SEVERITY.get(key) == severity)
        if total:
            badges.append(f'<span class="badge {severity}">{total} {label}</span>')
    return "".join(badges) or '<span class="badge ok">Nothing to fix or review</span>'


def _navigation(counts: Mapping[str, int]) -> str:
    links = "".join(
        f'<a href="#{key}">{escape(_TITLES[key])}{_count(key, entries)}</a>'
        for key, entries in counts.items()
    )
    return (
        '<nav aria-label="Sections"><a href="#summary">Summary</a>'
        f'{links}<a href="#glossary">Glossary</a></nav>'
    )


def render_html(graph: LineageGraph, report: MatchReport) -> str:
    doc = build_report_document(graph, report)
    tables = _tables(graph, doc)
    counts = {key: entries for key, (_, entries) in tables.items()}
    sections = [_section("summary", _summary(doc["counters"], counts))]
    sections += [_section(key, content, entries) for key, (content, entries) in tables.items()]
    return (
        '<!DOCTYPE html>\n<html lang="en"><head><meta charset="utf-8">'
        '<meta name="viewport" content="width=device-width,initial-scale=1">'
        f"<title>dbt lineage report</title><style>{_STYLE}</style></head><body>"
        f'<header><h1>dbt lineage report</h1><p class="status">{_status(counts)}</p></header>'
        f'<div class="layout">{_navigation(counts)}'
        f"<main>{''.join(sections)}{_glossary()}</main></div></body></html>\n"
    )


class ReportHtmlWriter:
    def __init__(self, path: Path) -> None:
        self._path = path

    def write(self, graph: LineageGraph, report: MatchReport) -> None:
        write_text(self._path, render_html(graph, report))
