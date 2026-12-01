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
- Runs **locally** through a CLI; manifests and configuration are read from disk, outputs are written to disk.
- Several projects, one environment per configuration file.
- Matching of sources against the physical relations exposed by models, seeds and snapshots.
- Quality report and graph exports.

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

Projects are identified by the central configuration, not by the dbt package name.

## 4. YAML configuration

```yaml
version: 1

environment: prod

projects:
  - name: upstream_project
    manifest: manifests/upstream_project/manifest.json

  - name: consumer_project
    manifest: manifests/consumer_project/manifest.json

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
  adapters/      # dbt manifest parsing, YAML config, output writers
  entrypoints/   # CLI
```

Domain rules — matching, ambiguities, overrides — are testable without any I/O. The parser accepts manifest variations: missing fields, null dependencies, seeds, snapshots, null relations.

## 7. Outputs

For each run:

- `graph.json`: nodes, edges and matching metadata;
- `edges.csv`: tabular export of cross-project links;
- `graph.graphml`: export for visualization tools;
- `report.html`: static, self-contained summary;
- `report.json`: parsing errors, unresolved sources, collisions, candidates, and a **project-level view** (producer projects and consumer projects of each project).

Each matching edge exposes the upstream project, the producer, the downstream source, the consumer if any, the matching method and the validation status.

The result is deterministic for the same inputs and configuration.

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
- Matching rules are covered by unit tests using anonymized manifests.

## 9. Decisions

- **No migration to `ref()` or dbt-loom**: existing `source()` declarations are kept and the lineage is enriched around them.
- **No physical merge of manifests**: the output is a separate central graph.
- **No unvalidated automatic fallback** on `database + table name`.
- **No data warehouse dependency** to compute the graph.
- **No dynamic UI required**: a static HTML report is enough for version 1.
