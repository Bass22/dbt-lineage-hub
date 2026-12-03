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
```

## The report

`report.json` (and its readable twin `report.html`) is the quality report of a build. It never changes the lineage on its own: it tells you what was linked, what was not, and why. Output is deterministic, so two reports can be diffed.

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

Reading from GCS needs the optional `gcs` extra (see Installation). Only locations starting with `gs://` are read from GCS; `bucket/object` without the prefix is treated as a local path. Authentication uses Application Default Credentials (`GOOGLE_APPLICATION_CREDENTIALS`, workload identity, `gcloud auth application-default login`); no secret goes in the config. An unreadable manifest becomes a `manifest_error` and exit code `1`; other projects are still processed. Writing outputs to GCS is not supported.

## Related projects

- [dbt-loom](https://github.com/nicholasyager/dbt-loom) injects the public models of upstream projects into a downstream dbt project so they can be used with cross-project `ref()`. This project instead keeps existing `source()` declarations and builds a centralized table-level lineage from the manifests, without modifying any dbt project.
- [dbt-multidocs](https://github.com/raghuramsirigiri/dbt-multidocs) merges several dbt projects into one self-contained lineage page.

This project is not affiliated with dbt Labs.
