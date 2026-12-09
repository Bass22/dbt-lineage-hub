"""report.html writer: a self-contained static page."""

import json
from collections import Counter
from collections.abc import Mapping, Sequence
from html import escape
from typing import Any

from dbt_lineage_hub.domain.edge import Edge
from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph
from dbt_lineage_hub.domain.lineage_view import dataset_builders
from dbt_lineage_hub.domain.relation import RelationKey

from .report_json import build_report_document
from .report_sections import BY_KEY, ISSUE_SECTIONS, SECTIONS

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
section>.count,summary>.count{float:right;margin-top:3px}
summary{display:block;list-style:none;cursor:pointer}
summary::-webkit-details-marker{display:none}
summary h2::before{content:"\\203A";display:inline-block;width:12px;margin-right:6px;
color:var(--muted);text-align:center;transition:transform .15s}
details[open]>summary h2::before{transform:rotate(90deg)}
summary:hover h2{color:var(--accent)}
summary .help{display:block;margin:2px 0 0 18px}
details[open]>summary .help{margin-bottom:14px}
.group{margin-top:8px;border:1px solid var(--line);border-radius:8px}
.group>summary{padding:8px 12px}
.group>summary::before{content:"\\203A";display:inline-block;width:12px;margin-right:6px;
color:var(--muted);text-align:center;transition:transform .15s}
.group[open]>summary::before{transform:rotate(90deg)}
.group[open]>summary{border-bottom:1px solid var(--line)}
.group>.scroll,.group>p,.group>pre{margin:10px 12px}
code.rel{color:var(--muted)}
p.help code{display:inline}
mark{padding:0 2px;border-radius:3px;background:#fdf1dc;color:#8a4b08}
pre.yaml{padding:10px 12px;border:1px solid var(--line);border-radius:6px;background:#fafbfc;
font:12px/1.5 ui-monospace,SFMono-Regular,Consolas,monospace;overflow-x:auto;user-select:all;
cursor:copy}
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
@media(prefers-reduced-motion:reduce){html{scroll-behavior:auto}
a.stat,summary h2::before{transition:none}}
@media print{body{background:#fff}nav{display:none}.layout{display:block}
section{break-inside:avoid}}
"""

_STATUS_LABELS = (("err", "to fix"), ("warn", "to review"))

_TOTALS = (
    ("projects", "Projects"),
    ("nodes", "Nodes"),
    ("sources", "Sources"),
    ("edges", "Edges"),
    ("match_edges", "Match edges"),
)
_LINK_SECTIONS = ("match_edges", "project_view")
# issue sections shown as groups rather than one flat table
_GROUPED = ("candidates", "unresolved_sources", "same_project")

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
    return f" {BY_KEY[key].severity}" if BY_KEY[key].severity else ""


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


# a section with more entries is folded: its title, explanation and count stay, a click opens it
_FOLD_AFTER = 20


def _section(key: str, content: str, entries: int | None = None) -> str:
    title, help_text = escape(BY_KEY[key].title), escape(BY_KEY[key].help)
    if entries is None:
        return (
            f'<section id="{key}"><h2>{title}</h2>'
            f'<p class="help">{help_text}</p>{content}</section>'
        )
    opened = " open" if entries <= _FOLD_AFTER else ""
    return (
        f'<section id="{key}"><details{opened}><summary>{_count(key, entries)}<h2>{title}</h2>'
        f'<span class="help">{help_text}</span></summary>{content}</details></section>'
    )


def _parts(relation: RelationKey) -> tuple[str, str, str]:
    return (relation.database, relation.schema, relation.identifier)


def _marked(relation: RelationKey | None, other: RelationKey | None = None) -> str:
    """A relation in monospace; with `other`, the parts that differ from it are highlighted."""
    if relation is None:
        return '<code class="rel">no relation</code>'
    theirs = _parts(other) if other is not None else _parts(relation)
    parts = (
        f"<mark>{escape(part)}</mark>" if part != their else escape(part)
        for part, their in zip(_parts(relation), theirs, strict=True)
    )
    return f'<code class="rel">{".<wbr>".join(parts)}</code>'


def _group(summary: str, count: int, content: str, opened: bool) -> str:
    state = " open" if opened else ""
    return (
        f'<details class="group"{state}><summary>{summary} <span class="count">{count}</span>'
        f"</summary>{content}</details>"
    )


def _yaml(value: str) -> str:
    """A YAML double-quoted scalar (a JSON string is one), escaped for HTML."""
    return escape(json.dumps(value))


def _candidates(issues: Sequence[Mapping[str, Any]], graph: LineageGraph) -> str:
    """Candidates by pair of projects: relations side by side, then the override entries."""
    if not issues:
        return '<p class="none">None.</p>'
    relations = {str(node.id): node.relation for node in graph.nodes}
    pairs: dict[tuple[str, str], list[tuple[str, str]]] = {}
    for issue in issues:
        for producer in issue["producers"][:1]:
            consumer, producer_project = issue["source"].split(":", 1)[0], producer.split(":", 1)[0]
            pairs.setdefault((consumer, producer_project), []).append((issue["source"], producer))
    groups = sorted(pairs.items(), key=lambda pair: (-len(pair[1]), pair[0]))
    opened = len(issues) <= _FOLD_AFTER or len(groups) == 1
    html = []
    for (consumer, producer_project), links in groups:
        rows, entries = [], []
        for source, producer in links:
            source_id, producer_id = source.split(":", 1)[1], producer.split(":", 1)[1]
            mine, theirs = relations.get(source), relations.get(producer)
            rows.append(
                (
                    _code(source_id) + _marked(mine, theirs),
                    _code(producer_id) + _marked(theirs, mine),
                )
            )
            entries.append(
                f"  - consumer_project: {_yaml(consumer)}\n"
                f"    source_unique_id: {_yaml(source_id)}\n"
                f"    producer_project: {_yaml(producer_project)}\n"
                f"    producer_unique_id: {_yaml(producer_id)}\n"
                "    status: confirmed\n"
                "    reason: &quot;&quot;  # who validated the link, and why\n"
            )
        content = (
            _table((f"Source ({consumer})", f"Producer ({producer_project})"), rows)
            + '<p class="help">Once a link is validated with the data owners, add its entry under '
            "<code>overrides:</code> in the configuration (one click selects the block).</p>"
            + f'<pre class="yaml">{"".join(entries)}</pre>'
        )
        summary = f"<b>{escape(consumer)}</b> ← <b>{escape(producer_project)}</b>"
        html.append(_group(summary, len(links), content, opened))
    return "".join(html)


def _unresolved(issues: Sequence[Mapping[str, Any]], graph: LineageGraph) -> str:
    """Unresolved sources by dataset; first, those reading a dataset built by other projects."""
    if not issues:
        return '<p class="none">None.</p>'
    relations = {str(node.id): node.relation for node in graph.nodes}
    builders = {
        dataset: sorted(project.value for project in projects)
        for dataset, projects in dataset_builders(graph.nodes).items()
    }
    datasets: dict[tuple[str, bool], list[str]] = {}
    for issue in issues:
        relation, project = relations.get(issue["source"]), issue["source"].split(":", 1)[0]
        dataset = relation.dataset if relation else ""
        # another project builds tables in this dataset, but not this one: probably a broken link
        broken = dataset in builders and project not in builders[dataset]
        datasets.setdefault((dataset, broken), []).append(issue["source"])
    groups = sorted(datasets.items(), key=lambda group: (not group[0][1], -len(group[1]), group[0]))
    opened = len(issues) <= _FOLD_AFTER or len(groups) == 1
    html = []
    for (dataset, broken), sources in groups:
        rows = [(_code(source) + _marked(relations.get(source)),) for source in sources]
        summary, content = f"<b>{escape(dataset or 'no relation')}</b>", _table(("Source",), rows)
        if broken:
            names = escape(", ".join(builders[dataset]))
            verb = "builds" if len(builders[dataset]) == 1 else "build"
            summary += f' <span class="badge warn">built by {names}</span>'
            content = (
                f'<p class="help">{names} {verb} tables in this dataset, but none of these: '
                "a model renamed or deleted, or a table written outside dbt?</p>" + content
            )
        html.append(_group(summary, len(sources), content, opened))
    return "".join(html)


def _grouped(groups: dict[Any, list[Any]], entries: int, render: Any) -> str:
    """Groups the largest first, open when the section is short or holds a single group."""
    if not groups:
        return '<p class="none">None.</p>'
    opened = entries <= _FOLD_AFTER or len(groups) == 1
    ordered = sorted(groups.items(), key=lambda group: (-len(group[1]), group[0]))
    return "".join(render(key, items, opened) for key, items in ordered)


def _same_project(issues: Sequence[Mapping[str, Any]]) -> str:
    """Same-project sources by project."""
    projects: dict[str, list[Mapping[str, Any]]] = {}
    for issue in issues:
        projects.setdefault(issue["source"].split(":", 1)[0], []).append(issue)

    def render(project: str, items: list[Mapping[str, Any]], opened: bool) -> str:
        rows = [(_codes([i["source"]]), _codes(i["producers"]), escape(i["detail"])) for i in items]
        table = _table(("Source", "Producer", "Detail"), rows)
        return _group(f"<b>{escape(project)}</b>", len(items), table, opened)

    return _grouped(projects, len(issues), render)


def _match_edges(graph: LineageGraph) -> tuple[str, int]:
    """Match edges by pair of projects (producer -> consumer), with the count of each method."""
    pairs: dict[tuple[str, str], list[Edge]] = {}
    for edge in graph.edges:
        if edge.is_match:
            key = (edge.upstream.project.value, edge.downstream.project.value)
            pairs.setdefault(key, []).append(edge)

    def render(pair: tuple[str, str], edges: list[Edge], opened: bool) -> str:
        methods = Counter(str(edge.method) for edge in edges)
        badges = " ".join(
            f'<span class="badge {escape(method)}">{n} {escape(method)}</span>'
            for method, n in sorted(methods.items(), key=lambda item: (-item[1], item[0]))
        )
        rows = [
            (
                _codes([str(e.upstream)]),
                _codes([str(e.downstream)]),
                _badge(str(e.method)),
                _badge(str(e.status)),
                escape(e.reason or ""),
            )
            for e in edges
        ]
        table = _table(("Producer", "Source", "Method", "Status", "Reason"), rows)
        summary = f"<b>{escape(pair[0])}</b> → <b>{escape(pair[1])}</b> {badges}"
        return _group(summary, len(edges), table, opened)

    entries = sum(len(edges) for edges in pairs.values())
    return _grouped(pairs, entries, render), entries


def _project_view(project_view: Mapping[str, Mapping[str, list[str]]]) -> tuple[str, int]:
    """One row per linked project; the projects linked to no other on one line."""
    rows, alone = [], []
    for project, links in project_view.items():
        if not any(links.values()):
            alone.append(project)
            continue
        rows.append(
            (
                f"<strong>{escape(project)}</strong>",
                _chips(links["producers"], links["indirect_producers"]),
                _chips(links["consumers"], links["indirect_consumers"]),
                _chips(links["pending_producers"] + links["pending_consumers"]),
            )
        )
    html = _table(("Project", "Producers", "Consumers", "Pending"), rows) if rows else ""
    if alone:
        html += (
            f'<p class="help">Not linked to any other project ({len(alone)}): {_chips(alone)}</p>'
        )
    return html or '<p class="none">None.</p>', len(project_view)


def _glossary() -> str:
    items = "".join(f"<dt>{term}</dt><dd>{escape(text)}</dd>" for term, text in _GLOSSARY)
    return f'<section id="glossary"><h2>Glossary</h2><dl>{items}</dl></section>'


def _tables(graph: LineageGraph, doc: Mapping[str, Any]) -> dict[str, tuple[str, int]]:
    """Rendered content and number of entries of each section, in display order."""
    rows: dict[str, tuple[Sequence[str], list[tuple[str, ...]]]] = {
        "manifest_errors": (
            ("Project", "Detail"),
            [(escape(e["project"]), escape(e["detail"])) for e in doc["manifest_errors"]],
        ),
        "project_cycles": (("Members",), [(_chips(cycle),) for cycle in doc["project_cycles"]]),
        "node_cycles": (("Members",), [(_codes(cycle),) for cycle in doc["node_cycles"]]),
    }
    for section in ISSUE_SECTIONS:
        if section.key not in _GROUPED:
            rows[section.key] = (
                ("Source", "Producers", "Detail"),
                [
                    (_codes([i["source"]]), _codes(i["producers"]), escape(i["detail"]))
                    for i in doc[section.key]
                ],
            )
    tables = {key: (_table(headers, body), len(body)) for key, (headers, body) in rows.items()}
    candidates, unresolved, same = (doc[key] for key in _GROUPED)
    tables["candidates"] = (_candidates(candidates, graph), len(candidates))
    tables["unresolved_sources"] = (_unresolved(unresolved, graph), len(unresolved))
    tables["same_project"] = (_same_project(same), len(same))
    tables["match_edges"] = _match_edges(graph)
    tables["project_view"] = _project_view(doc["project_view"])
    return {section.key: tables[section.key] for section in SECTIONS if section.key in tables}


def _summary(counters: Mapping[str, Any], counts: Mapping[str, int]) -> str:
    totals = "".join(
        f'<div class="stat"><b>{counters[key]}</b><span>{label}</span></div>'
        for key, label in _TOTALS
    )
    issues = "".join(
        f'<a class="stat{_tone(key, entries)}" href="#{key}"><b>{entries}</b>'
        f"<span>{escape(BY_KEY[key].title)}</span></a>"
        for key, entries in counts.items()
        if key not in _LINK_SECTIONS
    )
    return f'<div class="stats">{totals}</div><div class="stats">{issues}</div>'


def _status(counts: Mapping[str, int]) -> str:
    badges = []
    for severity, label in _STATUS_LABELS:
        total = sum(n for key, n in counts.items() if BY_KEY[key].severity == severity)
        if total:
            badges.append(f'<span class="badge {severity}">{total} {label}</span>')
    return "".join(badges) or '<span class="badge ok">Nothing to fix or review</span>'


def _navigation(counts: Mapping[str, int]) -> str:
    links = "".join(
        f'<a href="#{key}">{escape(BY_KEY[key].title)}{_count(key, entries)}</a>'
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
