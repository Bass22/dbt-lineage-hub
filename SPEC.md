# Specification — centralized dbt lineage

## 1. Goal

Each dbt project only sees its own lineage: tables coming from another project are declared as `source()` and the trail stops there.

This tool answers two questions across projects:

- **Who produces our sources?** For each source a project reads, which project and which model builds it.
- **Who consumes our products?** For each model a project publishes, which other projects read it, directly or indirectly.

It collects dbt manifests, assembles the multi-project lineage and produces a browsable graph **without modifying the dbt projects**.

The graph keeps the dbt distinction between `source`, `model`, `seed` and `snapshot`. When a source matches a table produced by another project, the producer is added while the source stays visible:

```text
producer model → declared source → consumer model
```

The output is a **central graph**, not a synthetic `manifest.json` meant to be consumed as a native dbt manifest.

## 2. Scope

### Version 1

- **Table-level** lineage.
- Runs **locally** through a CLI; configuration is read from disk and outputs are written to disk. Manifests are read from disk or from Google Cloud Storage (`gs://`, backlog M11); outputs are written to disk or to Google Cloud Storage (backlog M17).
- Several projects, one environment per configuration file.
- Matching of sources against the physical relations exposed by models, seeds and snapshots.
- Quality report and graph exports.
- **Model lineage view** in the interactive `graph_view.html` (self-contained): filter on a dbt model and see its dependencies across projects, one color per project.

### Version 2 (to be defined)

- Deployment target. The tool must stay **cloud-agnostic**: no cloud SDK in the core, object storage plugged in behind ports.
- Versioned storage of manifests and outputs, automatic triggering.

### Out of scope

Column-level lineage, running models, orchestrating their build.

## 3. Lineage rules

### Dependencies declared in dbt

Existing manifest dependencies (`depends_on`) are kept with their dbt identifiers and their upstream → downstream direction.

Ephemeral models are part of the logical lineage inside a project, but they do not produce physical tables.

### Sources matching upstream relations

An exact match uses the relation rendered in the manifest: `relation_name` first, otherwise:

```text
database + schema + alias/identifier
```

The rendered `database`, `schema` and `alias` are the reference. **`config.schema = null` does not mean the relation is unknown**: the rendered schema is still available.

A source is automatically linked to a producer from another project only when the match is unique. Every link records how it was resolved: `exact`, `configured` or `candidate`.

### Uncertain matches

A match on `database + table name` alone is never treated as exact. When it is unique it is a **candidate**:

- always listed in the report;
- turned into an edge flagged `candidate` / `pending` only if `allow_unique_database_table_candidate` is `true`;
- turned into a `configured` / `confirmed` edge by an explicit override.

Sources with no producer stay visible as external sources.

### No cycles

A source pointing to a relation of its **own** project is not linked to its producer. Such sources often read tables that the same project updates, for instance in incremental models; linking them would create cycles or suggest a wrong lineage.

Cycles can still appear across projects (A reads B, B reads A). They are **detected and reported**, never removed: `report.json` lists `project_cycles` (groups of projects that depend on each other through confirmed cross-project match edges) and `node_cycles` (groups of nodes in a cycle, over declared and confirmed match edges). Pending candidate edges are ignored. Each cycle is a sorted list of members; cycles are sorted too.

Projects are identified by the central configuration, not by the dbt package name.

## 4. YAML configuration

```yaml
version: 1

environment: prod

projects:
  - name: upstream_project
    manifest: manifests/upstream_project/manifest.json

  - name: consumer_project
    manifest: gs://my-bucket/dbt/consumer_project/manifest.json

matching:
  allow_unique_database_table_candidate: false

overrides:
  - consumer_project: consumer_project
    source_unique_id: source.consumer_project.exposed.fact_kpi
    producer_project: upstream_project
    producer_unique_id: model.upstream_project.fact_kpi
    status: confirmed
    reason: "Validated by the data owner"
```

`manifest` is a local path (relative to the config file) or a `gs://bucket/object` URI. The URI scheme selects the reader; there is no storage block. GCS authentication relies on Application Default Credentials (`GOOGLE_APPLICATION_CREDENTIALS`, workload identity, `gcloud auth application-default login`), never on secrets in the config. The GCS client is an optional extra (`pip install dbt-lineage-hub[gcs]`) used by an adapter only; the core stays cloud-agnostic. An unreadable `gs://` manifest (not found, access denied, network, invalid content) is a `manifest_error` like any other.

The output directory (`--out`) is a local directory or a `gs://bucket[/prefix]` URI, with the same ADC authentication and the same optional extra. Outputs are rendered locally first and uploaded only when all of them are rendered. The caller chooses the prefix (for example one per run); the tool defines no versioning convention. Exit codes: `0` success, `1` at least one `manifest_error`, `2` invalid config or invalid `--out`, `3` outputs could not be written.

## 5. Known case: same table, different schema

In real manifests, some models are rendered in one schema of the producer project while the matching sources of the consumer project point to another schema of the same database. Table names match, the declared physical relations do not.

The tool must:

- report these cases as candidates or unresolved;
- create a link only after an explicit override, or flagged as `candidate` when the option is enabled;
- keep that link clearly distinct from exact matches.

Manifests carry everything needed for table lineage. The full dbt projects are not required.

## 6. Architecture

Clean Architecture, kept pragmatic. The domain depends on no cloud provider, no storage format and no user interface.

```text
src/dbt_lineage_hub/
  domain/        # nodes, edges, relation keys, matching rules
  application/   # use cases and ports
  adapters/      # dbt manifest parsing, YAML config, output renderers and writers
  entrypoints/   # CLI
```

Domain rules — matching, ambiguities, overrides — are testable without any I/O. The parser accepts manifest variations: missing fields, null dependencies, seeds, snapshots, null relations.

## 7. Outputs

For each run, in the `--out` directory or under the `--out` GCS prefix:

- `graph.json`: nodes, edges and matching metadata;
- `edges.csv`: tabular export of cross-project links;
- `graph.graphml`: export for visualization tools;
- `report.html`: static, self-contained summary (no script). It starts with the counters (issue counters are colored by severity: to fix, to review) and a section navigation showing the number of entries per section; each section starts with a one-sentence explanation, and a glossary defines the link vocabulary (`exact`, `configured`, `candidate`, `confirmed`, `pending`). A section with more than 20 entries is folded (native `<details>`, no script): its title, explanation and count stay visible and a click opens it; shorter sections are open. Sections come in the order of what to do: to fix (manifest errors, invalid overrides), to review (collisions, candidates, cycles), then information (unresolved and same-project sources, match edges, project view). **Candidates** are grouped by pair of projects (consumer ← producer): each shows the source and the producer with their relations side by side, the parts that differ highlighted, and the override entries to add under `overrides:` once a link is validated (one click selects the block). **Unresolved sources** are grouped by dataset. The sources of a project that read a dataset in which **other** projects of the hub build tables come first, flagged with those projects: they probably point to a renamed or deleted model. Then the other groups, the largest first (a project's own sources in its own dataset are usually tables loaded outside dbt, not flagged). Same-project sources are grouped by project and match edges by pair of projects (producer → consumer, with their methods); the project view lists the projects linked to no other on one line;
- `graph_view.html`: self-contained interactive view of cross-project links, with a dataset-level Table/Graph view and a model lineage view (see below);
- `report.json`: parsing errors, unresolved sources, collisions, candidates, project and node cycles, and a **project-level view** (producer projects and consumer projects of each project).

Each matching edge exposes the upstream project, the producer, the downstream source, the consumer if any, the matching method and the validation status.

The result is deterministic for the same inputs and configuration.

### Interactive view (`graph_view.html`)

A single file: graph data embedded as JSON, vanilla JS and CSS inline, **no CDN, no server, no network access**. It opens by double-click. It is deterministic for the same inputs and configuration. Project colors (see *One color per project* below) and the legend are shared by all views; the current view and focus are kept in the URL hash (`#view=<table|graph|lineage>&focus=<key>`, plus `dir=up|down` and `depth=<1..5|all>` in the lineage view) so a state can be shared. The browser's Back and Forward move between the states explored: opening a model or the start screen, changing view or focus adds a history entry; filters (direction, depth, consumer depth, level, hidden projects, free text) replace the current one.

**Layout.** The toolbar has two rows: the views with their own controls, then the legend (one line) and the focus chip, so the legend does not move when the view changes. When no link matches the filters, a hint says what to do. Animations are short and disabled when the system asks for reduced motion.

**Table view** (existing). One row per *(producer project, producer dataset, consumer project)* built from matching edges: number of produced tables and of consumer models. Columns are sortable; a row expands into the produced tables, their relation, the consuming models and the method / status. Pending candidates are flagged. A **consumer depth selector** (`direct` by default, 2 to 5, unlimited; `cdepth=<2..5|all>` in the URL hash) sets how far downstream of each matched source consumers are followed, across projects, through dbt and matching edges; the model count, the details and the free-text filter follow it. It also applies to the project level of the Graph view.

**Graph view** (backlog M10, M11). Upstream on the left, downstream on the right, with a **level selector** (`#level=project|dataset`):

- **Project** (default, most readable): producer project → consumer project, **cross-project links only** (from matching edges; intra-project edges would be self-loops), one link per pair (width grows with the number of tables, dashed when pending). A project box shows the project name; its database (where most of its models are built) is on hover.
- **Dataset**: upstream dataset → downstream dataset over **all dependencies** (dbt `declared` and matching, intra-project included), one link per dataset pair; dependencies inside a single dataset are ignored. A dataset can appear on both sides. **One box per dataset**: a dataset in which a single project builds tables (models, seeds, snapshots) is shown once, under that project, with the sources of other projects that read it. A link then goes straight from that dataset to the dataset of the reading models, and a match inside it is ignored like any dependency inside a dataset. A dataset built by several projects, or by none (external), keeps one box per project that uses it. A box shows the project and the schema; the database is added when it is not the project's own (the one where most of its models are built), as for an external dataset. The width and label of a link count the distinct upstream resources; the free-text filter matches project and dataset names.

Clicking a project node focuses on it and shows the dataset level; clicking a dataset node focuses on its dependencies (click again to clear). A chip clears the focus; the level can be changed at any time. Hovering a node highlights its links; zoom (wheel, or the `+` / `−` / `Fit` controls) and pan (drag). Model-level dependencies are explored in the Model lineage view; there is no table or model level in the Graph view.

**Shared filters** (existing). Free-text filter (project, dataset, table, model); clicking a project or dataset focuses on it, and a chip clears the focus. **Legend project toggles** apply to all views: in the Table and Graph views (both levels), a hidden project removes every row or link where it is the producer or the consumer.

**Lineage view** (backlog M9, T90, M24). The first tab and the default view, no separate file; a shared link keeps its view (`#view=table`, `#view=graph`). The same lineage at three levels: projects, datasets and models. Requirements:

- **Start: the lineage of all projects** (T104): with nothing focused, the view shows every project linked to another, drawn as at the project level: producers on the left, their readers to the right (layers, each in the order of the projects it reads), the width of a link by its number of tables; the projects linked to no other are listed underneath. A click on a project opens its lineage; the title (`dbt lineage`) comes back here. The search stays in the toolbar: clicking it while it is empty lists up to 8 entry points, the tables read by the most projects through confirmed matches (the best table of each producer project first). The level switch shows Projects (the other levels need a focus); direction and depth are hidden.
- **Model filter**: a search box that lists the matching boxes as you type (name, project, relation or `unique_id`; several words narrow the search). Models, seeds, snapshots and sources can be selected. **One suggestion per box**: a source merged into its producer's box is not listed again. A suggestion shows the type (shape), the name, the project in its color, the colors of the reading projects and the relation (`database.schema.table`). Tables built in the hub come first, the most read first; at most 12 suggestions, then the number of other matches. Arrow keys and Enter pick a suggestion, Escape closes the list. Typing never changes the view, and **erasing the search keeps the current lineage**. Enter without a suggestion opens the only box that matches; otherwise the view says how many nodes match, or that none does.
- **Levels** (T103): a switch chooses the level. **Projects**: a box per project, a link where a project reads another through matches (its width by the number of tables, dashed when pending). **Datasets**: a box per dataset (the T93 rule: a dataset built by a single project is that project's), a link where tables of one dataset feed another (green across projects, grey inside one). **Models**: the boxes described below. Direction, automatic depth, `+k`, hover and Back / Forward work at every level. The focused box shows its content one level down as a pill (`17 datasets ›`, `5 tables ›`; a double click does the same), which opens it as the focus. The switch zooms out to the boxes holding the focus, and back in to the box zoomed out from; from a project straight to models, without such a box, it opens the project's table read by the most projects. The URL keeps the level (`level=project|dataset`) and the focused box (`focus=<key>`) or the box opened (`in=<level>:<key>`). The line and shape legend is shown at the model level only.
- **Dependencies shown**: the focused box and its upstream and downstream dependencies, **across projects**, following both dbt dependencies and matching edges. A toggle chooses upstream, downstream or both; a depth selector limits the traversal. The default depth is **automatic**: the whole lineage when it has at most 60 boxes (most lineages), otherwise the most levels that stay within 60 boxes, at least 1; the selector shows it (`Depth: auto (2)`), and `unlimited` or 1 to 5 can be chosen. When levels are hidden, the stats say how many boxes are shown out of the whole lineage, and a box whose neighbours on its outer side are hidden shows `+k`: clicking it shows the next level of that branch only, without moving the view.
- **Same table, one box**: a producer and the sources linked to it by an `exact` match read the same relation; they are shown as **one box** (the producer's). `configured` and `pending` matches are not merged: their relations may differ, so they keep two boxes and a styled link. Selecting one of the merged sources focuses that box. A merged match is not a traversal level: the depth counts dbt dependencies and unmerged matches only. Likewise, **an external table is one box**: the sources that read the same relation with no producer in the hub (external) are merged, whatever their projects. Read by several projects, it is a neutral box with a dashed outline, its dataset (`database.schema`) instead of a project, and one piece of its outline per reading project (as on a frontier box); its downstream shows every project that reads it. Sources of a single project reading the same external table are one box of that project.
- **One color per project**: each node is colored by its project and every project has its own color (30 distinct colors, then generated hues). Projects that appear together get the most different colors: first those linked by a cross-project match or reading the same table, then those two links apart; unlinked projects take the remaining colors. Colors are deterministic for the same projects and links (a new project or link may change some colors).
- **Contextual legend** (all views): one line with the projects of the current view (Table rows, Graph links, lineage boxes and their reading projects) plus the hidden ones, so they can be shown again; clicking a project hides or shows it in every view. When they all fit, they are in alphabetical order; otherwise the most present come first and `+N` stands for the rest: N counts the projects of the view that are not on the line (hidden projects, listed last, are not counted). `+N` (or `All projects (N)` when nothing is cut) opens the full list: the projects of the view with their number of boxes, links or rows, then every other project, with a search above 12 projects, `only` to hide every other project and `Show every project`. The list opens under its button and stays open while projects are shown or hidden; a click elsewhere or Escape closes it. In the Model lineage view, the line and shape legend folds into a `Key` button when the row is too narrow for it.
- **Node information**: the box shows the name, then its project (in a darker shade of its color, so that colors can be told apart without the legend) and its schema; the full relation, with the database, is on hover. The fill color gives the project and the **shape** gives the type (model: rounded corners, source: round ends, seed: square corners, snapshot: `◷` before the name), with a shape legend. Hovering shows a short text: name, type and project, relation, and the one fact that matters (external, same project, read by). Sources without a producer (external) have a distinct marker. A source whose relation is produced by its own project (not linked, see §3 "No cycles") is **not** external: it has its own neutral marker and names that producer on hover.
- **Edge distinction**: dbt dependency vs. cross-project matching edge; matches with a status other than validated (candidate, ambiguous, override) are visually distinct and expose the method and reason on hover.
- **Frontier box**: a merged box has a hybrid shape (producer corners on the left, source round end on the right). The left half of its outline has the producer color; the right half is split into one piece per reading project (sorted, up to 5, then `+N`), and the hover text lists them with their number of sources.
- **Navigation**: the view opens centered on the focused model at a readable zoom (`Fit` shows the whole lineage); same zoom and pan as the Graph view; hovering a node highlights its direct links.
- **Entry points**: from the Table view (expanded rows), clicking a produced table or consumer model opens its lineage (`#view=lineage&focus=<id>`).

## 8. Acceptance criteria

- Manifests are read and validated, with explicit format errors.
- Existing `model → model` dependencies are kept.
- `source` nodes stay distinct from models.
- Exact matches use the full rendered relation.
- Candidates based on a table name only are identified as such.
- "Same table, different schema" cases are not linked without validation.
- Sources sharing a source name but pointing to different tables stay distinct.
- Ambiguities, external sources and missing projects appear in the report.
- For a given project, the report lists the projects producing its sources and the projects consuming its models.
- `graph_view.html` lets one select a model and displays its upstream and downstream dependencies across projects, colored by project with a legend; the page works offline from a single file.
- Matching rules are covered by unit tests using anonymized manifests.

## 9. Decisions

- **No migration to `ref()` or dbt-loom**: existing `source()` declarations are kept and the lineage is enriched around them.
- **No physical merge of manifests**: the output is a separate central graph.
- **No unvalidated automatic fallback** on `database + table name`.
- **No data warehouse dependency** to compute the graph.
- **Lightweight interactive UI in version 1**: a single self-contained HTML file (embedded data, vanilla JS, no CDN, no backend). A full web application remains out of scope.
