# dbt-lineage-hub

Centralized table-level lineage across several dbt projects, built from their `manifest.json` files. See [SPEC.md](SPEC.md) and [backlog.md](backlog.md).

## Installation

```bash
uv sync                # local manifests only
uv sync --extra gcs    # also read manifests from gs:// (installs google-cloud-storage)
```

A plain `uv sync` removes the `gcs` extra again. To be safe, pass the extra on each run: `uv run --extra gcs dbt-lineage-hub ...`.

## Usage

```bash
uv run dbt-lineage-hub build --config config.yml --out out/
# with gs:// manifests
uv run --extra gcs dbt-lineage-hub build --config config.yml --out out/
# publish the outputs to GCS
uv run --extra gcs dbt-lineage-hub build --config config.yml --out gs://my-bucket/lineage/run-1
```

`--out` is a local directory or a `gs://bucket[/prefix]` URI. With GCS, the outputs are rendered locally first and uploaded only if all of them are rendered; existing objects with the same name are overwritten. Exit codes: `0` success, `1` at least one `manifest_error`, `2` invalid config or invalid `--out`, `3` outputs could not be written. Required rights and the Cloud Run / Airflow setup, container image and release: [docs/deployment.md](docs/deployment.md).

## Configuration example

```yaml
version: 1
projects:
  - name: upstream_project
    manifest: manifests/upstream/manifest.json
  - name: consumer_project
    manifest: gs://my-bucket/dbt/consumer/manifest.json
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

## Outputs

`build` writes six deterministic files (no timestamps, sorted keys):

| File | Content |
|---|---|
| `graph.json` | Nodes, declared and match edges (`method`, `status`, `reason`). |
| `report.json` | Quality report, see below. |
| `report.html` | Readable static twin of the report. |
| `edges.csv` | One row per producer → source → consumer, with method and status. |
| `graph.graphml` | The same graph with typed attributes, for graph tools. |
| `graph_view.html` | Interactive single-file view, see below. |

## Test fixtures

`tests/fixtures/manifests/` holds two anonymized manifests (`upstream.json`, `downstream.json`) and their `config.yml`; they feed the acceptance tests. They are generated from real manifests with one shared mapping, so cross-project matches survive:

```bash
uv run python tools/anonymize_manifest.py --mapping private/mapping.json \
  --manifest private/<upstream>.json tests/fixtures/manifests/upstream.json \
  --manifest private/<downstream>.json tests/fixtures/manifests/downstream.json
```

The tool keeps only lineage fields and replaces projects, databases, schemas, source names, tables and `unique_id`s with stable pseudonyms. `private/` (mapping, `denylist.txt`, real manifests) is Git-ignored. `tests/test_no_client_data.py` fails if a denylisted term appears anywhere in the repository, and is skipped when `private/denylist.txt` is absent.

## The report

`report.json` (and its readable twin `report.html`) is the quality report of a build. It never changes the lineage on its own: it tells you what was linked, what was not, and why. Output is deterministic, so two reports can be diffed.

`report.html` opens on the counters: issues to fix (manifest errors, invalid overrides) are red, issues to review (cycles, collisions, candidates) are amber. A navigation lists every section with its number of entries, and the glossary of the link vocabulary closes the page. Sections come in the order of what to do: to fix, to review, then information. A section with more than 20 entries is folded: click its title to open it (open the ones you need before printing). Candidates are grouped by pair of projects, with both relations side by side (the parts that differ are highlighted) and the override entries to paste under `overrides:` once a link is validated: one click selects the block. Unresolved sources are grouped by dataset; those of a project reading a dataset built by other projects of the hub come first, flagged `built by …`: they probably point to a renamed or deleted model. Same-project sources are grouped by project, match edges by pair of projects with their methods, and the project view puts the projects linked to no other on one line. It is a static page: no script, no network access, printable.

| Section | Meaning | What to do |
|---|---|---|
| `manifest_errors` | A manifest could not be read or parsed (other projects are still processed). | Fix the path, access or file. |
| `unresolved_sources` | Sources with no producer in any project: external sources or a missing project. | Add the missing project, or accept them as external. |
| `collisions` | A source matches **several** producers; no link is created. Not necessarily a duplicate model. | Check with the data owners, then add an override. |
| `candidates` | A unique match on `database + table name` only (e.g. same table, different schema). Not an exact match. | Validate, then add an override, or enable `allow_unique_database_table_candidate`. |
| `same_project` | Sources reading a relation of their own project; deliberately not linked (avoids cycles). | Nothing, informational. |
| `invalid_overrides` | Overrides that point to unknown sources or producers. | Fix the override in the config. |
| `project_cycles`, `node_cycles` | Projects or nodes that depend on each other. Detected and reported, never removed. | Review the design of the cross-project dependencies. |
| `project_view` | For each project: producers, consumers, their indirect and pending variants. | Impact analysis between projects. |
| `counters` | Totals per section, match methods and statuses. | Track quality over time, or use as a CI check. |

Link vocabulary: `method` is `exact` (full rendered relation), `configured` (override) or `candidate`; `status` is `confirmed` or `pending`. Only `candidate` links are `pending`.

How to use it:

- **Improve matching**: collisions and candidates show recurring patterns to fix in the dbt projects or settle with overrides. The tool never guesses.
- **Prepare overrides**: each `candidates` and `collisions` entry gives the source and the possible producers, ready to copy into `overrides:`.
- **Follow quality**: compare `counters` between two builds (before and after a change, or in CI).
- **Impact between projects**: read `project_view` to know who feeds or consumes a project.

The report may contain real project and table names: keep it out of version control.

## The interactive view

`graph_view.html` is a single file that opens by double-click (no server, no network access). The first toolbar row holds the level, the search and, on the right, the direction, the depth and the display (`Graph` or `Table`); the second row is the project legend and the counts of the view. The legend is one line with the projects of the view (the most present first when they do not all fit): click one to hide it, or `+N` / `All projects (N)` for the full list, with a search. At the model level, the line and shape legend sits next to it, or behind `Key` when the row is too narrow for it. Every project has its own color, and projects that appear together get the most different ones.

- **Lineage**, at three levels chosen in the toolbar: **Projects**, **Datasets** and **Models**. The focused box shows its content one level down (`17 datasets ›`, or a double click); the switch zooms out, and back in to where you were. It opens on the lineage of all projects (those linked to no other underneath): click one, or search a project, dataset, model, seed, snapshot or source, to see its upstream and downstream dependencies across projects; an empty search lists the tables read by the most projects. The title (`dbt lineage`) comes back to it, and the browser's Back and Forward move between the boxes, levels and displays explored.
- **In a lineage**: it opens centered on the selected model; hover a node to highlight its direct links. A large lineage opens at the depth that fits about 60 boxes (`Depth: auto (2)`, the stats say how many are shown); `+k` next to a box shows the next level of that branch, and the depth selector also offers `unlimited` and 1 to 5. A source with no producer is marked `⚠ external`; a source that reads a table of its own project is marked `↺ same project` (never linked, to avoid cycles) and names that producer on hover.
  - **One box per table**: a model and the sources of other projects that read it through an exact match share one box. Its outline is the producer color on the left and one piece per reading project on the right (up to 5, then `+N`); `configured` and `pending` matches keep two boxes. The depth selector does not count a merged match as a level. An external table (no producer in the hub) is one box too: read by several projects, it is neutral and dashed, with its dataset and one piece of its outline per reading project, and its downstream shows all of them.
  - **Shapes**: the color is the project, the shape is the type: model (rounded corners), source (round ends), seed (square corners), snapshot (`◷`), model read as a source (both). A box shows the name, then its project (in its color) and schema; hover for the full relation and details.
  - **Search**: type part of the name of a project, dataset, model or table, or of a relation (several words narrow it), then pick a suggestion with the mouse, or with the arrow keys and Enter: a project or a dataset opens its lineage at its level. There is one suggestion per box, with its project and relation. Erasing the search keeps the lineage on screen. Out of editing, the field shows where the focus sits (`sales_core › schema_008 › table_1463`): click a part to zoom out to it, anywhere else to search again.
- **Projects and datasets**: a project box shows its number of models and datasets (its database on hover). A dataset built by a single project appears once, under that project, even when other projects read it; the database is shown only when it is not the project's own (an external dataset).
- **Graph or Table**: `Table` shows the same lineage as a table, one row per box: side and distance, name, project (type and relation for a model, number of tables for a dataset, of models and datasets for a project) and its links; sort by any column, click a row to focus on it. With nothing focused, it lists the links between projects with their number of tables.

In the graph, zoom with the wheel or the `+` / `−` / `Fit` buttons and pan by dragging. The level, focus and display are kept in the URL, so a state can be shared; a link to the former `Table` or `Graph` view opens the lineage of all projects. Like the report, it may contain real names: keep it out of version control.

## Manifest locations

`manifest` is a local path (relative to the config file) or a `gs://bucket/object` URI:

```yaml
version: 1
projects:
  - name: upstream_project
    manifest: gs://my-bucket/dbt/upstream/manifest.json
  - name: consumer_project
    manifest: manifests/consumer/manifest.json
```

Reading from GCS needs the optional `gcs` extra (see Installation). Only locations starting with `gs://` are read from GCS; `bucket/object` without the prefix is treated as a local path. Authentication uses Application Default Credentials (`GOOGLE_APPLICATION_CREDENTIALS`, workload identity, `gcloud auth application-default login`); no secret goes in the config. An unreadable manifest becomes a `manifest_error` and exit code `1`; other projects are still processed. Outputs can also be written to GCS with `--out gs://bucket[/prefix]` (same authentication and extra, see Usage).

## Related projects

- [dbt-loom](https://github.com/nicholasyager/dbt-loom) injects the public models of upstream projects into a downstream dbt project so they can be used with cross-project `ref()`. This project instead keeps existing `source()` declarations and builds a centralized table-level lineage from the manifests, without modifying any dbt project.
- [dbt-multidocs](https://github.com/raghuramsirigiri/dbt-multidocs) merges several dbt projects into one self-contained lineage page.

This project is not affiliated with dbt Labs.

## License

MIT, see [LICENSE](LICENSE).
