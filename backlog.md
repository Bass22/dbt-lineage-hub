# Backlog — dbt-lineage-hub

Reference: [SPEC.md](SPEC.md). **Goal**: know who produces our sources and, indirectly, who consumes our products. One task = one short PR. Status: `[ ]` to do, `[~]` in progress, `[x]` done.

## Working rules

- **TDD**: red test → minimal code → refactor. No production line without a test that requires it.
- **Pragmatic Clean Architecture**: `domain` (pure Python, no I/O, no dependency) ← `application` (use cases + ports) ← `adapters` / `entrypoints`. A port exists only where inversion is really needed (I/O).
- Code, file names, commits: **English**.
- Unit tests run on objects built in memory; anonymized manifests are reserved for adapter and acceptance tests.
- No client data in the repository: `private/` is ignored by Git.
- **Docs first, docs after**: update SPEC.md / backlog.md before any code; update README.md and other docs after each code change (see AGENTS.md).

## Decisions

| Topic | Decision |
|---|---|
| Stack | Python 3.12, uv, pytest, ruff, mypy (strict) |
| V1 | **Local** run through a CLI, reads and writes on disk |
| V2 | Deployment target to be defined, **cloud-agnostic** (no cloud SDK in the core) |
| Node identity | `(project, dbt unique_id)` — `project` comes from the config, not from the dbt package |
| Relation key | `relation_name` without quoting, otherwise `database + schema + (alias \| identifier \| name)` |
| Unique `database + table` candidate | `allow_unique_database_table_candidate: false` (default) → listed in the report, no edge. `true` → edge with `method=candidate`, `status=pending` |
| Override | Edge with `method=configured`, `status=confirmed`; takes precedence over everything else |
| Same project | A source is never linked to a producer of its own project (no cycles) |
| `exact_relation`, `cross_project_only` flags | Removed: always true in V1 |
| Layout | `src/dbt_lineage_hub/{domain,application,adapters,entrypoints}`, flat modules until a sub-folder is justified |

## Findings from the real manifests (to cover with tests)

- Manifest schema `v12`, dbt 1.8.0 and 1.11.2; top-level key `functions` exists in only one of them.
- `depends_on.nodes` is `null` on seeds.
- Ephemeral models have no `relation_name`.
- Many models have `config.schema = null` but a rendered `schema`.
- `alias` ≠ `name` on some models; sources have no `alias` (use `identifier`).
- Several sources of one project can point to the same relation.
- Node types to ignore: `test`, `operation`.

---

## M0 — Foundations

- [x] **T01 — Project init.** `git init`, `uv init` (package `dbt_lineage_hub`, `src/` layout), Python `.gitignore` + `private/`, pytest/ruff/mypy configured in `pyproject.toml`. *Done when*: `uv run pytest`, `ruff check` and `mypy` pass on a smoke test.
- [~] **T02 — CI.** GitHub Actions workflow: lint, types, tests. *Done when*: pipeline is green.
- [x] **T03 — Architecture guard.** Test that fails if `domain` imports `application`, `adapters` or a third-party library, or if `application` imports `adapters`. *Done when*: green, and red on a forbidden import.

## M1 — Domain: model

- [x] **T04 — `ProjectId` and `NodeId`.** Immutable, non-empty, sortable value objects. *Tests*: equality, empty value rejected, ordering.
- [x] **T05 — `RelationKey`.** `database`, `schema`, `identifier`. *Tests*: equality, partial key `database + identifier` used for candidates.
- [x] **T06 — `RelationKey.parse(relation_name)`.** Strips backticks, double quotes and brackets. *Tests*: the 3 quoting styles, segment count ≠ 3 → explicit error.
- [x] **T07 — `Node`.** `id`, `resource_type` (`model`/`seed`/`snapshot`/`source`), `name`, `relation: RelationKey | None`, `materialized`. Property `is_physical_producer` (false for `source` and `ephemeral`). *Tests*: each type, ephemeral.
- [x] **T08 — `Edge`.** `upstream`, `downstream`, `kind` (`declared`/`match`), and for `match`: `method` (`exact`/`configured`/`candidate`), `status` (`confirmed`/`pending`), `reason`. *Tests*: a `declared` edge rejects `method`; a `match` edge requires it.
- [x] **T09 — `ProjectLineage`.** Aggregate of one project: nodes + declared edges. *Tests*: duplicate `unique_id` rejected, edge to an unknown node rejected.
- [x] **T10 — `LineageGraph`.** Multi-project nodes and edges, **deterministic order** (sorted by id). *Tests*: same content inserted in two orders → identical output; duplicate edges removed.

## M2 — Domain: matching

- [x] **T11 — `ProducerIndex`.** Indexes physical producers by `RelationKey` and by partial key. *Tests*: ephemeral models and sources excluded; several producers on one relation all kept.
- [x] **T12 — Exact match.** A source is linked when **exactly one** producer from **another** project has the same `RelationKey` → `exact`/`confirmed` edge. *Tests*: nominal case; different schema → no link.
- [x] **T13 — Same-project guard.** Producer in the source's own project → no edge, `same_project` issue. *Tests*: source read by an incremental model of the same project.
- [x] **T14 — Ambiguity.** ≥ 2 producers for one relation → no edge, `ambiguous` issue listing the producers. *Tests*: collision between two projects.
- [x] **T15 — Candidate detection.** No exact match and **exactly one** producer from another project on `database + identifier` → `candidate` issue. *Tests*: same database and table, different schemas (SPEC §5); 2 candidates → `ambiguous`; same table in another database → nothing.
- [x] **T16 — Optional candidate edge.** Flag `true` → `candidate`/`pending` edge; `false` → issue only. *Tests*: both values.
- [x] **T17 — Overrides.** A valid override creates a `configured`/`confirmed` edge with its `reason` and takes precedence over exact and candidate matches. *Tests*: override on a "different schemas" case; override to a producer of the same project rejected.
- [x] **T18 — Invalid overrides.** Unknown `unique_id` or project → `invalid_override` issue, no edge, no crash. *Tests*: unknown source, unknown producer, missing project.
- [x] **T19 — External sources.** No producer and no candidate → `external` issue, source node kept. *Tests*: two sources sharing a `source_name` but pointing to different tables stay two distinct nodes.
- [x] **T20 — Project-level view.** From match edges: for each project, its producer projects (upstream) and its consumer projects (downstream), direct and indirect. *Tests*: chain A → B → C: C is an indirect consumer of A; `pending` candidates reported separately.
- [x] **T21 — `build_global_lineage`.** Assembles declared edges + match edges + issues into a `LineageGraph` and a `MatchReport`. *Tests*: `producer → source → consumer` chain present; `model → model` kept; same result whatever the project order.

## M3 — dbt adapter (parsing)

- [x] **T22 — Envelope validation.** Invalid JSON, `metadata`/`nodes`/`sources` missing or wrongly typed → `ManifestError` with an explicit message. Unknown top-level keys accepted. *Tests*: one case per error.
- [x] **T23 — Node parsing.** `model`/`seed`/`snapshot` → `Node`; `test`, `operation` and others ignored. *Tests*: one node of each type.
- [x] **T24 — Relation resolution.** `relation_name` first, otherwise `database + schema + alias|identifier|name`; null relation accepted. *Tests*: `config.schema = null`, `alias ≠ name`, ephemeral, missing fields.
- [x] **T25 — Source parsing.** → `Node` of type `source` with its `RelationKey`. *Tests*: `identifier ≠ name`, missing `relation_name`.
- [x] **T26 — Declared edges.** `depends_on.nodes` → upstream → downstream edges. *Tests*: missing `depends_on`, `nodes: null`, dependency on an ignored node (test) or an unknown node → dropped with a warning.

## M4 — Config adapter

- [x] **T27 — `LineageConfig` model + YAML loading.** `version`, `environment`, `projects[name, manifest]`, `matching`, `overrides`. *Tests*: SPEC.md example, default values.
- [x] **T28 — Config validation.** Unsupported version, duplicate project, missing field, unknown key, override `status` ≠ `confirmed` → explicit `ConfigError`. *Tests*: one case per error.

## M5 — Application

- [x] **T29 — Ports.** `ManifestReader` (location → `ProjectLineage`) and `LineageWriter` (graph + report → output). `Protocol` only, with in-memory fakes for tests.
- [x] **T30 — `BuildLineage` use case.** Config → read manifests → `build_global_lineage`. *Tests with fakes*: 2 nominal projects.
- [x] **T31 — Tolerance to failing manifests.** Unreadable or missing manifest → `manifest_error` issue, other projects are still processed, orphan sources stay visible. *Tests*: 1 project out of 2 failing.
- [x] **T32 — `ExportLineage` use case.** Calls every configured `LineageWriter`. *Tests*: all writers called, a writer error is propagated.

## M6 — Outputs

- [x] **T33 — Local manifest reader.** `ManifestReader` on the file system (composes T22–T26). *Tests*: missing file, valid file.
- [x] **T34 — `graph.json`.** Nodes, edges, match metadata, format version; sorted keys. *Tests*: snapshot + two runs produce identical bytes.
- [x] **T35 — `report.json`.** Parsing errors, unresolved sources, collisions, candidates, invalid overrides, counters, project-level view (T20). *Tests*: one issue of each type; producers and consumers of a project.
- [x] **T36 — `edges.csv`.** Columns: upstream project, producer, downstream source, consumer if any, method, status, reason. *Tests*: one row per consumer; source without consumer.
- [x] **T37 — `graph.graphml`.** Typed node and edge attributes. *Tests*: XML read back, attributes present.
- [x] **T38 — `report.html`.** Self-contained static page (no CDN): summary, tables of issues and match edges. *Tests*: sections present, HTML escaping.

## M7 — CLI

- [x] **T39 — Command `dbt-lineage-hub build --config <path> --out <dir>`.** Wires the adapters. *Tests*: run on synthetic fixtures, files produced.
- [x] **T40 — Exit codes and logs.** `0` success, `1` at least one manifest failed, `2` invalid config; issue summary on stderr. *Tests*: one case per code.

## M8 — Anonymized fixtures and acceptance

- [x] **T41 — Manifest slimming.** Tool `tools/anonymize_manifest.py`: keeps only the fields needed for lineage (drops macros, docs, SQL, descriptions, columns, paths). *Tests*: kept and dropped fields.
- [x] **T42 — Consistent pseudonymization.** Deterministic replacement of databases, schemas, project names, tables and `unique_id`, with **one mapping shared across manifests** (cross-project matches must survive). Mapping stored in `private/`. *Tests*: same input → same output; a relation shared by two manifests stays shared.
- [x] **T43 — Fixture generation + leak test.** Fixtures in `tests/fixtures/manifests/`. *Tests*: no term from the denylist (`private/denylist.txt`) anywhere in the repository; test skipped when `private/` is absent.
- [x] **T44 — End-to-end acceptance test.** CLI on the two anonymized fixtures, checks the criteria of SPEC.md §8: `model → model` dependencies kept, sources distinct, exact matches on the full relation, "different schemas" cases not linked without an override then linked with one, producer/consumer view per project, complete report, deterministic output.
- [x] **T45 — README.** Install, config example, command, description of the outputs.

## M9 — Model lineage view (in `graph_view.html`)

- [x] **T46 — Lineage view data.** Pure function building the view model from the global lineage: nodes (id, name, type, project, relation, external flag), edges (kind, status, method, reason), project list with deterministic color palette. *Tests*: palette stable and distinct per project, external source flagged.
- [x] **T47 — Traversal.** Pure function: from a node, upstream/downstream/both with depth limit, across projects (dbt + matching edges). *Tests*: cross-project chain, depth limit, direction, cycle-safe.
- [x] **T48 — "Model lineage" view in `GraphViewHtmlWriter`.** Third view next to Table/Graph, same file and same project colors: model search, direction/depth controls, legend toggles, edge styling by kind/status, links from the Table/Graph views, URL hash. Existing views unchanged. *Tests*: existing `test_graph_view_html` still green, no external URL, data embedded and escaped, byte-identical across two runs.
- [x] **T49 — Acceptance.** No new writer (already wired in the CLI); E2E check on the anonymized fixtures: selecting a model shows its cross-project dependencies. *Tests*: file produced, expected nodes/colors present.

## M10 — Graph view levels

- [x] **T50 — Project / dataset / table levels in the Graph view.** Level selector (default project), drill-down on click, row-level filter at table level, `level=` in the URL hash. Table and Model lineage views unchanged. *Tests*: existing `test_graph_view_html` green, level selector present, deterministic output.
- [x] **T51 — Superseded by T52.** A model level was tried in the Graph view and removed: Model lineage already covers it.
- [x] **T52 — Graph view: project and dataset levels only.** Table and model levels removed; the dataset level aggregates all dependencies (dbt and matching, intra-project included), the project level stays cross-project. *Tests*: only `project` and `dataset` options, intra-project dbt edges embedded, existing tests green.

## M11 — GCS manifest reading

Scope: read manifests from `gs://` URIs. **Out of scope**: writing outputs to GCS (`--out gs://…`) and versioning convention (both stay in V2). **Decision (YAGNI)**: no `storage:` block in the YAML; the URI scheme selects the adapter and authentication relies on ADC (`GOOGLE_APPLICATION_CREDENTIALS`, workload identity, `gcloud auth application-default login`), never on secrets in the config. A `storage.gcs` block (billing project, custom endpoint, `base_uri`) can be added later without breaking `version: 1`.

```yaml
projects:
  - name: upstream_project
    manifest: gs://my-bucket/dbt/upstream/manifest.json
  - name: consumer_project
    manifest: manifests/consumer/manifest.json   # local, unchanged
```

- [x] **T53 — Docs first.** SPEC.md §4: `manifest` accepts a local path or `gs://bucket/object`; ADC authentication; core stays cloud-agnostic. *Done when*: SPEC.md and this section agree.
- [x] **T54 — Config validation of `gs://` URIs.** `manifest` accepts a local path or a `gs://` URI; `gs://`, `gs://bucket`, `gs://bucket/` → explicit `ConfigError`. *Tests*: valid URI, each invalid shape, local path unchanged.
- [x] **T55 — `GcsManifestReader`.** `ManifestReader` adapter: split URI, download bytes, `parse_manifest`. Client injected through a lazy factory; `google-cloud-storage` imported lazily with a clear message (`pip install dbt-lineage-hub[gcs]`) when missing. 404, 403, network and invalid manifest → `ManifestReadError`. *Tests*: fake client, no network; one case per error.
- [x] **T56 — `RoutingManifestReader`.** `gs://` → `GcsManifestReader`, anything else → `LocalManifestReader`; the GCS client is created on the first `gs://` only. *Tests*: routing per scheme, GCS client not created for local-only configs.
- [x] **T57 — CLI wiring.** `BuildLineage(RoutingManifestReader(...))`, nothing else changes. *Tests*: mixed local + `gs://` config with a fake client; a failing GCS project becomes a `manifest_error` and the others are still processed (exit code `1`).
- [x] **T58 — Packaging.** Optional extra `gcs = ["google-cloud-storage"]` in `pyproject.toml`, `uv lock`, mypy override for the untyped imports if needed. *Tests*: architecture guard stays green (no cloud import in `domain` / `application`).
- [x] **T59 — Docs after.** README (config example, extra installation, ADC authentication), AGENTS.md if needed; mark T53–T58 `[x]`. *Done when*: `pytest`, `ruff check`, `ruff format --check` and `mypy` are green; output still byte-identical across two runs.

## M12 — Cycle detection

- [x] **T60 — Report dependency cycles.** Pure function (strongly connected components, iterative) applied to projects (confirmed cross-project match edges) and to nodes (declared + confirmed match edges). `MatchReport.project_cycles` / `node_cycles`, `report.json` sections + counters, `report.html` section, CLI summary line. *Tests*: no cycle, project cycle, node cycle, pending edge ignored, self-loop ignored for projects, deterministic order.

## M13 — Self-explanatory report

- [x] **T61 — Explain terms in `report.html`.** One-sentence help text under each section title and a glossary of the link vocabulary (`exact`, `configured`, `candidate`, `confirmed`, `pending`). Section titles unchanged, text static (deterministic), no external resource. README gets a "The report" section. *Tests*: every section has a help text, glossary lists all five terms, existing `test_report_html_sections_and_escaping` green, byte-identical across two runs.

## M14 — Consumer depth in Table / Graph

- [x] **T62 — Consumer depth selector.** Table and project-level Graph followed only the direct consumers of a matched source; a selector (direct, 2–5, unlimited; `cdepth` in the URL hash) now follows downstream edges across projects. Docs: SPEC §7. *Tests*: selector present, off by default beyond direct, existing view tests green.
- [x] **T63 — Legend project toggles in Table / Graph.** The legend toggle only affected the Model lineage view; it now also hides rows and links (table, project and dataset levels) involving a hidden project. Docs: SPEC §7. *Tests*: hidden-project filtering present in the template, existing view tests green.

## M15 — Agent skills

- [x] **T64 — QA and refactor skills.** `.github/skills/qa-recette/SKILL.md` (acceptance checklist on anonymized fixtures: build, exit codes, byte-identical output, tolerance to failing manifests, candidates without edge, self-contained `graph_view.html`) and `.github/skills/refactor/SKILL.md` (behavior-preserving cleanup limited to the code touched by the task). Both short, on demand, built on pytest/ruff/mypy and `tests/architecture/`. Docs: AGENTS.md section "Agent skills". *Done when*: both skills exist and are referenced in AGENTS.md.

## M16 — Frontend design

Scope: presentation of the two HTML outputs only. No change to the data, the matching, the URL hash or the other outputs. Still single self-contained files: no CDN, no script in `report.html`, vanilla JS in `graph_view.html`. Kept light: no framework, no build step, short animations disabled under `prefers-reduced-motion`.

- [x] **T65 — `report.html` layout.** Summary first as counter cards (issue counters link to their section and are colored by severity: to fix / to review), section navigation with the number of entries per section, method and status as badges, identifiers in monospace (one per line, wrapping after `:` and `.` only), columns empty on every row dropped, direct vs. indirect projects distinct in the project view, glossary last, responsive and printable. Docs: SPEC §7, README "The report". *Tests*: cards, navigation counts, badges and section anchors present; existing `report.html` tests green (titles, help texts, glossary terms, escaping, no script, byte-identical across two runs).
- [x] **T66 — `graph_view.html` toolbar and readability.** Two-row toolbar (views as a segmented control with their controls, then legend and focus chip) so switching views no longer shifts the legend; zoom controls (`+`, `−`, `Fit`) and smoother wheel zoom; Model lineage opens centered on the focused model at a readable zoom and highlights direct links on hover; hint when nothing is displayed; link labels no longer overlap; opaque nodes; rows expanding in place and badges in the Table view; edge legend shows the edge colors; legend toggles are buttons. Docs: SPEC §7, README "The interactive view", AGENTS.md. *Tests*: zoom controls, hint, legend buttons and reduced-motion rule present; existing `test_graph_view_html` green (self-contained, levels, consumer depth, legend filtering, deterministic).
---

## M17 — GCS output writing

Scope: `--out gs://bucket[/prefix]` publishes the six outputs to GCS (ADC, `gcs` extra). **Out of scope**: versioning convention (the caller chooses the prefix), other providers, `--config` on GCS. **Decisions**: outputs are rendered by the existing local writers into a temporary directory, then uploaded (no change to the six writers; nothing is uploaded if rendering fails); a failed upload exits with code `3`; `--out` is read as a string so `gs://` is not mangled into a path.

- [x] **T67 — Docs first.** SPEC §2, §4, §7: `--out` accepts a local directory or `gs://bucket[/prefix]`; exit code `3` when outputs cannot be written.
- [x] **T68 — `GcsOutputWriter`.** `LineageWriter` wrapping the local writers: render into a temporary directory, then upload each file (sorted) with its content type. Client created lazily. Any failure → `OutputWriteError`. *Tests*: fake client, no network; object names with and without prefix, trailing slash; content types; bytes identical to the local output; upload failure; nothing uploaded when rendering fails.
- [x] **T69 — CLI wiring.** `--out` parsed as a string; `gs://` → `GcsOutputWriter`, anything else unchanged; invalid URI → exit `2` before the build; `OutputWriteError` → explicit message, exit `3`. *Tests*: six objects uploaded with a fake client; local runs unchanged.
- [x] **T70 — `docs/deployment.md`: permissions.** Required rights per identity (the service account running the job on Cloud Run or Airflow), no secret and no key file (ADC / workload identity only):

  | Resource | Role | Why |
  |---|---|---|
  | Manifest buckets (read) | `roles/storage.objectViewer` | Read `manifest.json` (`storage.objects.get`) |
  | Output bucket | `roles/storage.objectUser` | Create and overwrite the six outputs (`objects.create`, `objects.delete`) |
  | Config file, if on GCS | `roles/storage.objectViewer` | Only if the config is mounted from a bucket |
  | Cloud Run job | `roles/run.invoker` for the Airflow service account | Trigger the job from Airflow |
  | Job service account | `roles/iam.serviceAccountUser` for the Airflow service account | Allow Airflow to run the job as that account |
  | Reader of the outputs | `roles/storage.objectViewer` on the output bucket (or IAP) | Open `graph_view.html` and `report.html` |

  Rules: grant roles at **bucket** level, not project level; one dedicated service account for the job; no `storage.admin`; `objectCreator` alone is not enough (it cannot overwrite). Also documents: the `gcs` extra, the exit codes `0/1/2/3` and what Airflow should do with each, the `--out` prefix convention (`gs://bucket/lineage/{{ ds }}`), and that the outputs contain real project and table names (private bucket only). *Done when*: the file exists and is linked from README and AGENTS.md.
- [x] **T71 — Docs after.** README (usage, exit codes, link to `docs/deployment.md`), SPEC, AGENTS.md; remove "Writing outputs to GCS is not supported".

## M18 — Container image and release

Scope: a container image running the CLI (Cloud Run job, any container runtime), published to GHCR on a version tag. **Out of scope**: Airflow DAG, Cloud Run job provisioning (infrastructure code), event-driven triggering. **Decisions**: multi-stage build on `python:3.12-slim` with uv and the `gcs` extra; non-root user; `ENTRYPOINT ["dbt-lineage-hub"]` so the job arguments are just `build --config … --out …`; the config is mounted or baked by the caller, never in the image; `.dockerignore` excludes `private/` and everything that is not needed to build.

- [x] **T72 — Docs first.** This section; `docs/deployment.md` gets "Image" and "Release".
- [x] **T73 — `Dockerfile` and `.dockerignore`.** *Done when*: `docker build` succeeds, `docker run <image> build --help` works, the image contains no `private/`, tests or `.git`, and runs as non-root. *Status*: the `uv sync` step was validated outside Docker (no dev dependency, `gcs` present); the first `docker build` is run by CI (job `image`).
- [x] **T74 — Release workflow.** `.github/workflows/release.yml`: on tag `v*`, build and push `ghcr.io/<owner>/dbt-lineage-hub:<tag>` (and `latest`), `permissions: packages: write`, no secret other than `GITHUB_TOKEN`. CI also builds the image (no push) on pull requests. *Done when*: the workflow is valid and the tag push publishes the image.
- [x] **T75 — Docs after.** `docs/deployment.md` (build, run locally, Cloud Run job arguments, release procedure), README, AGENTS.md commands.

## M19 — Security review skill

- [x] **T76 — Security review skill.** `.github/skills/security-review/SKILL.md`: review checklist limited to the code touched by the task (client data leaks, secrets, untrusted input, HTML outputs, GCS/IAM, image, CI, dependencies). Short, on demand, no new tool. Docs: AGENTS.md section "Agent skills". *Done when*: the skill exists and is referenced in AGENTS.md.

## M20 — Refactoring

Scope: behavior-preserving cleanup found by a code review at commit `551a678`. No new feature; every output stays byte-identical before and after each task, error messages and exit codes included. Anything that changes behavior is listed in "Open points" (3–8) and needs a decision first. Suggested order: T77, T78, T79, T80, then the others in any order.

- [x] **T77 — Linear duplicate detection in `ProjectLineage`.** `ids.count(i)` runs once per node (quadratic on every manifest); use a `Counter`. *Tests*: existing duplicate-id test green, same error message.
- [x] **T78 — Relation and edge helpers in the domain.** `RelationKey.__str__` (`database.schema.identifier`) and `RelationKey.dataset` (`database.schema`); `Edge.is_match` and `Edge.is_pending`; `ViewNode.dataset`. They replace the hand-written relation rendering (`lineage_view.py`, `graphml.py`, `graph_view_html.py`), the `kind is EdgeKind.MATCH` filters (`cycles`, `project_view`, `lineage_view`, `edges_csv`, `report_json`, `report_html`) and the three copies of `method.value if method else None` (`serialization`, `graphml`, `graph_view_html`). `render_view` no longer zips `lineage.nodes` with `graph.nodes`. *Tests*: unit tests for the new properties; outputs byte-identical.
- [x] **T79 — Shared GCS module.** `adapters/gcs.py` holds `GCS_SCHEME`, the URI splitting (`split_gcs_uri` and `split_gcs_destination` are near duplicates), the client factory and the error reason (`_reason` exists in both GCS adapters; keep the two 404 wordings). Today `yaml_config`, `routing_manifest_reader`, `gcs_output_writer` and the CLI import these from `gcs_manifest_reader`, and `default_client_factory` raises `ManifestReadError`, which `GcsOutputWriter` has to catch and convert. The factory raises a neutral error; each adapter maps it to its own port error. *Tests*: existing GCS reader, writer and CLI tests green; `FakeBlob` / `FakeClient` (duplicated in two test modules) moved to one shared fake.
- [x] **T80 — Render functions and one file writer.** Every output exposes `render_x(graph, report) -> str` (already true for `report.html` and `graph_view.html`); one generic writer and one table `file name → renderer` replace the six `__init__(path)` + `write_text` classes and `_local_writers` in the CLI. `GcsOutputWriter` uploads the rendered strings directly, without a temporary directory. *Tests*: outputs byte-identical locally and on the fake GCS client; "nothing uploaded when rendering fails" still holds. *Note*: the local writer now renders every file before writing any, like the GCS one.
- [x] **T81 — One manifest loading path.** `LocalManifestReader` and `GcsManifestReader` end with the same block (`parse_manifest`, `ManifestError` → `ManifestReadError` prefixed by the location); extract it. *Tests*: existing reader tests green, same messages.
- [x] **T82 — One description per report section.** Key, title, help text, severity and issue kind live in four dicts (`_SECTIONS` in `report_json.py`; `_TITLES`, `_HELP`, `_SEVERITY` in `report_html.py`), plus a hard-coded list of the five issue sections in `_tables`. One ordered table of descriptors. *Tests*: existing report tests green; `report.json` and `report.html` byte-identical.
- [x] **T83 — `graph_view.html` script cleanup.** One breadth-first walk (`consumersWithin` duplicates `walk`, `forward` duplicates `down`); drop the unused `r` parameter of `rowMatches`; rename the local `level` of `renderLineage` that shadows the global one. No change to the embedded data or the URL hash. *Tests*: existing `test_graph_view_html` green; the three views checked by hand (`qa-recette`). *Status*: script refactored and outputs diffed on the fixtures (only the script differs); the three views still to be checked by hand in a browser (qa-recette).
- [x] **T84 — Shared test builders.** `nid`, `model`, `source`, `declared` and `match` are redefined in six test modules (`adapters/sample.py`, `test_matching`, `test_lineage_view`, `test_cycles`, `test_model`, `test_use_cases`) with different defaults (`db`/`d`, `sch`/`s`). One `tests/builders.py`. *Tests*: suite green, same number of tests.
- [x] **T85 — Small domain cleanups.** `apply_override` computes the known projects once per run instead of once per override; the candidate reason (`same database and table, different schema`) is one constant; `_confirmed` in `cycles.py` is renamed (it also keeps declared edges); `build_global_lineage` receives `manifest_errors` instead of `BuildLineage` patching the report with `replace`. *Tests*: existing domain and application tests green.

## M21 — Lineage view: same-table readability

- [x] **T86 — Same-project sources are not external.** A source with no match edge whose relation is produced by exactly one physical producer of its own project (the `same_project` case) is flagged as external in the lineage view (157 sources on the fixtures). The view model carries that producer instead (`ViewNode.own_producer`); `external` is true only when there is none. `graph_view.html` shows a neutral marker (`↺ same project`, no dashed border) and names the producer on hover. No change to `graph.json`, the report or matching. *Tests*: unit test in `test_lineage_view` (same-project source not external, producer carried; ambiguous same-project relation stays external), embedded data in `test_graph_view_html`.

- [x] **T87 — One box per table in the lineage view.** From the prototype reviewed in a browser (open point 9). A source linked by an `exact` match is merged into its producer's box (`ViewNode.merged_into`, embedded as `m`); `configured` and `pending` matches are not merged. `traverse` takes the merge map: merged nodes are one node and a merged match is not a depth level; the template walk does the same. Frontier box: hybrid shape, producer color on the left half of the outline, one piece per reading project on the right half (up to 5, then `+N`). Node type shown by shape (model, source, seed, snapshot) with a shape legend; box subtitle is the relation only; short hover text. Search: project only for duplicate names, nothing opens while typing, several matches in one box open it, a message when ambiguous or not found. No change to `graph.json`, the report or matching. *Tests*: `merged_into` for exact only (not configured, not pending); `traverse` with the merge map (identity, depth); embedded `m`; shape legend and no prototype switch in the template; acceptance on the fixtures.

## M22 — Scale to ~30 projects

The team plans to connect 20+ manifests (~30 projects, some unrelated; a table read by at most ~5 projects). Update: 50+ real projects tried. The views must suit any number of projects (2 to 50+): adaptive designs only, checked on the fixtures (2 projects) and on a 55-project synthetic demo.

- [x] **T88 — Load test.** Synthetic manifests built from the anonymized fixtures (copies with their own database, links by pointing sources at another copy), measured in Chrome. A: 30 projects, 24,380 nodes; B: 30 projects, 55,800 nodes. Build 1.7 s / 3.8 s (0.24 / 0.52 GB); `graph_view.html` 4.8 / 11 MB, opens in 0.2 / 0.45 s; Table and Graph project level ~20 ms; dataset level ~130 ms; typical lineage ~15 ms, largest 0.36 s (1,351 boxes); search typing ~32 ms per key with 55,800 suggestions. *Conclusion*: no performance work needed; readability is the issue (legend of 30 projects, close generated hues, dense dataset level). The generator stayed outside the repository.
- [x] **T89 — Project colors from the links, contextual legend.** `project_colors(projects, project_links(graph))`: 30 distinct colors (10 hues x 3 lightness tiers, OKLCH), most linked projects first, each taking the free color farthest (OKLab) from its direct neighbours (cross-project match or same table read), then from the neighbours of its neighbours; unlinked projects take what is left; generated hues beyond 30. The legend lists the projects of the current view and the hidden ones, with an `All projects (N)` button. *Tests*: distinct and stable colors, more than 30 projects, linked projects far apart, the most linked project first, `project_links` (matches and co-readers, not same-project nor declared edges), legend structure in the template.
- [x] **T90 — Model lineage first.** Default view and first tab; a shared link keeps its view. Start screen when no model is selected: search in the middle, a one-line summary (projects, models, sources) and up to 8 entry points from `most_read` (tables read by the most projects through confirmed matches, best table of each producer project first), with producer and reader colors; clearing the search goes back to it. *Tests*: `most_read` ranking, per-project diversity, pending not counted; tab order and default view, start screen structure, embedded `top`. *Finding*: at a narrow width the lineage toolbar (project legend + link and shape legend) takes about half the height; to look at separately.
- [x] **T91 — Graph project level: one label per link.** The project level grouped its links by Table row (producer project, dataset, consumer project), so the links between two projects were drawn once per dataset, on top of each other, with overlapping labels (already on `main`; SPEC §7 asks for one link per pair). `graphLinks()` now groups by (producer project, consumer project) and sums the datasets on that link. Fixtures: 4 overlapping links become 1 (37 tables); 30-project demo: 74 become 19. *Tests*: structural test on `graphLinks()` (the template JS is not run by the tests, see open point 4); checked in Chrome, including the click on a project that opens the dataset level.
- [x] **T93 — Graph dataset level: one box per dataset.** A source carries the relation of the table it reads, and the dataset level keyed its boxes by (node project, dataset): a dataset read by another project was drawn twice, under its producer and under the reader (`downstream · schema_006` for a dataset built by `upstream`), joined by the match links (fixtures: 5 datasets; 30-project demo: 46). `dataset_projects(nodes)` (domain): dataset → the project that builds tables in it (physical producers: models, seeds, snapshots), when it is the only one; embedded as `dataset_projects`. The dataset level puts every node of such a dataset under that project. A dataset built by several projects, or by none (external), keeps one box per project. Box label: the database is no longer hidden when it is not the project's own (`dbOf`), so an external dataset read by `downstream` shows `downstream · db_003.schema_017` instead of `downstream · schema_017`. Fixtures: 55 boxes and 41 links become 47 and 37, datasets drawn under two projects 5 → 1 (external); 30-project demo: 852 boxes and 742 links become 702 and 668, 46 → 21 (all external). Focused on a producer project, the links now reach the datasets of the reading models (demo: 35 cross-project links instead of 23 links to copies of its own datasets). No change to `graph.json`, the report, matching, the Table view or the project level. *Tests*: `dataset_projects` (single builder, several builders, external, ephemeral), `build_lineage_view`, embedded `dataset_projects` and structural checks of the template, acceptance on the fixtures (every exact match inside one dataset box, only datasets without a single builder still split); checked in Chrome at 1440 px and 390 px. *Not in scope*: a table read by two sources of one project is counted twice on a link (already on `main`, 2 links on the fixtures).
- [x] **T94 — Model lineage: search and navigation.** Erasing the search went back to the start screen (T90 rule), which lost the lineage when one only wanted to search another model; the native suggestion list repeated a table once per source reading it (14 entries for one table of the 55-project demo) and showed no project color. Own suggestion list: one entry per box, with type shape, name, project in its color, reader colors and relation; built tables first, the most read first; 12 suggestions at most; arrow keys, Enter, Escape. Erasing keeps the lineage; the title goes back to the start screen; Back / Forward move between the models, views and focuses explored (history entries), filters replace the current entry. *Tests*: structural checks of the template (no native list, combobox and listbox, one entry per box, no return to the start screen on erase, title link, history entries and `popstate`); checked in Chrome on the fixtures and the 55-project demo.
- [x] **T95 — The project rather than the database.** With 50+ projects, colors alone no longer tell projects apart, and the database is noise for readers. Lineage boxes show the project (darker shade of its color) and the schema under the name, instead of the relation; the full relation stays on hover. Start screen entries show the project and schema; Graph project boxes show the project name only (`sales_core`, not `sales_core (db_sales_core)`), the database on hover. The dataset level is unchanged (T93: the database only for external datasets). *Tests*: structural checks of the template (box subtitle, start screen entry, project label); checked in Chrome on the fixtures and the 55-project demo.
- [x] **T96 — Legend on one line.** With 55 projects the legend wrapped over up to 7 rows: at 721 px the Graph toolbar took 328 px of 755 (43 %), and the line and shape legend added rows in Model lineage (T90 finding). One line: the projects of the view (and hidden ones), alphabetical when all fit, otherwise the most present first and `+N`; `+N` or `All projects (N)` opens the full list (projects of the view with their weight, the other projects, a search above 12 projects, `only`, `Show every project`). The line and shape legend folds into a `Key` pop-up when the row is too narrow. With 2 projects nothing changes. Measured at 721 px on the 55-project demo: Graph toolbar 328 → 149 px. *Tests*: structural checks of the template (one-line legend, `+N` and full list, `Key`, legend measured after the focus chip); checked in Chrome at 1400, 721 and 390 px on the fixtures and the 55-project demo.
- [x] **T97 — Report: fold the long sections.** With 55 projects `report.html` was 530,000 px tall (9,562 unresolved sources, 1,495 same-project sources, 1,486 match edges listed in full). A section with more than 20 entries is folded with a native `<details>` (the page stays static, no script): title, explanation and count stay visible, a click on the title opens it; shorter sections, empty ones included, are open. 55-project demo: 530,000 → 1,900 px; fixtures: the 3 candidates and the project view stay open, the long lists are folded. *Tests*: folded and open sections, explanation kept in the summary, no script; checked in Chrome.
- [x] **T98 — One box per external table.** An external table (no producer in the hub) read by several projects was one source box per project, so its readers could not be seen together and the search listed it once per project. `external_merge_map(nodes)` (domain): the external sources reading the same relation are merged into the first by id (`merged_into`, embedded as `m`, like T87); `LineageView.merged` gives both merges to `traverse`. In the view, a table read by several projects is a neutral box with a dashed outline, its dataset instead of a project and one outline piece per reading project; a single project's duplicates are one box of that project. No change to `graph.json`, the report or matching. Fixtures: 16 external tables read by several sources of one project become one box each. 55-project demo: a table of an external database read by 13 projects is one neutral box whose downstream shows the 13 projects, and the search lists 11 entries instead of 36 for its name. *Tests*: `external_merge_map` (one project and several; matched and single sources left out), `LineageView.merged` with `traverse`, embedded `m`, acceptance on the fixtures (16 tables, one box each; exact merges unchanged); checked in Chrome.
- [x] **T99 — Model lineage: automatic depth, branches on demand.** The default depth was unlimited: a widely read table opened 341 boxes on the 55-project demo (591 at most). Measured: the median lineage has 7 boxes and 95 to 97 % have at most 60 (fixtures: 40 models above, demo: 973 of 18,485). Default `Depth: auto`: the whole lineage up to 60 boxes, otherwise the most levels within 60 boxes (at least 1), shown in the selector; `unlimited` and 1 to 5 stay available (`depth=all` in the URL). A box with hidden neighbours on its outer side shows `+k`; a click shows the next level of that branch, keeping the clicked box in place. `traverse(..., opened=...)` is the tested reference of the walk with opened branches. The view pans just enough to show the opened level. Demo: `table_1463` opens at `auto (2)` with 47 of 341 boxes; fixtures: `table_1311` at `auto (1)` with 34 of 108. *Tests*: `traverse` with opened nodes (merged sources too), structural checks of the template (options, automatic depth, `+k`, walk); checked in Chrome on the fixtures and the 55-project demo (expand, depth options, URL).
- [x] **T100 — Report: what to handle first, candidates ready to validate.** Sections were in a technical order (unresolved sources before candidates, invalid overrides after same-project sources), and a candidate showed two unique_ids and a detail repeated on every row, without the relations to compare or the override to write. Sections now follow the order of what to do (to fix, to review, information), the navigation and summary cards too. Candidates are grouped by pair of projects (consumer ← producer, most candidates first): source and producer side by side with their relations, the differing parts highlighted (`<mark>`), and the override entries for the pair, selected in one click (`user-select: all`, no script). Groups follow the section folding (T97): open when the section is, a single group is always open. No change to `report.json`. 55-project demo: 172 candidates in 41 pairs. *Tests*: section order, candidate group with the highlighted parts and the override entries; acceptance: the entries of the report pasted under `overrides:` turn every fixture candidate into a `configured` link; checked in Chrome.
- [x] **T101 — Report: unresolved sources by dataset, probably broken ones first.** 9,562 unresolved sources were listed one by one on the 55-project demo, and a source pointing into a dataset built by a project of the hub (a renamed or deleted model, or a table written outside dbt) looked like any external source. `dataset_builders(nodes)` (domain): dataset → the projects that build tables in it (`dataset_projects` keeps those with a single builder). The section groups the sources by dataset. Sources of a project reading a dataset built by **other** projects of the hub come first, flagged `built by <projects>` (probably a renamed or deleted model); then the other groups, the largest first; each group lists its sources with their relation. A project's own sources in its own dataset are not flagged: on the fixtures all 345 unresolved sources in built datasets are of that kind (tables loaded outside dbt), and flagging them would be noise. Groups follow the section folding. No change to `report.json`. Fixtures: 645 sources in 24 groups, none flagged; 55-project demo: 9,562 in 459 groups, the 15 flagged ones (224 sources) first. *Tests*: `dataset_builders`; flagged group first, own-project source not flagged; checked in Chrome.
- [x] **T102 — Report: links grouped by project.** The 1,495 same-project sources and 1,486 match edges of the 55-project demo were flat lists, and the project view had one empty row per unlinked project (13). Same-project sources are grouped by project, match edges by pair of projects (producer → consumer, largest first) with the count of each method in the group header; the projects linked to no other are listed on one line under the project view. Groups follow the section folding. No change to `report.json`. 55-project demo: 55 project groups, 42 pairs (`finance_core → finance_ledger`, 51 exact, first), 13 unlinked projects on one line; the report is 5,709 px tall (530,000 before T97). *Tests*: groups by project and by pair with their methods, unlinked projects on one line; checked in Chrome.
- [x] **T108 — Legend list: stays open, right count.** Reported in use: in the full project list (`+N`, T96), a click on a project hid it but closed the list at once, so filtering several projects did not seem to work; and the number in `+N` did not match the list. The list is drawn again on each change: the clicked line had left the page, and the click looked like a click outside. The pop-ups now test the path of the click taken when it happens (`composedPath`), so the list stays open while projects are toggled; it also opens under its button rather than at the left of the row. The count: cutting a chip moved the next ones left, so a later chip (a hidden project) could come back while projects of the view were cut, and `+N` counted the hidden projects too. The line now keeps a prefix (from the first chip that does not fit, all go behind `+N`) and N counts the projects of the view only (at 721 px on the demo, after hiding two projects: `+2`, not `+3`). *Tests*: structural checks of the template (click path, list position, prefix, count); checked in Chrome at 721 px (show, hide, `only`, `Show every project`).

## M23 — Maintainability

- [ ] **T92 — `graph_view.html` template out of the Python string.** The HTML, CSS and JS of the view (about 800 lines) live in one Python string in `adapters/graph_view_html.py` (`E501` ignored there on purpose), so they get no syntax highlighting, no linting and noisy diffs; every JS change in M21–M22 was checked with `node --check` by hand. Move them to package files (for instance `adapters/graph_view/page.html`, `style.css`, `app.js`) read with `importlib.resources` and assembled at render time into the same single self-contained page. Behavior-preserving: `graph_view.html` byte-identical before and after on the fixtures. Makes open point 4 (tests for the template JS) easier. *Check*: the files are shipped by `uv_build` in the wheel and in the container image. *Tests*: existing `test_graph_view_html` and acceptance tests green, outputs byte-identical.

## M24 — One lineage at three levels

Batch 3, validated on a prototype on the fixtures and a 55-project demo (lanes per project were tried and dropped: hard to read). The Graph and Table views become levels and a display of a single lineage view, and the start screen becomes the lineage of all projects.

- [x] **T103 — Lineage at three levels.** Projects and datasets could only be seen in the Graph view, bipartite, unlike the model lineage. The lineage view gets a level switch (Projects, Datasets, Models): the same engine (focus in the middle, upstream left, downstream right, automatic depth, `+k`, hover, Back / Forward) on the project links (matches, summed per pair of projects) and on the dataset links (T93 boxes, all dependencies). The focused box shows its content one level down as a pill (`17 datasets ›`; double click too). The switch zooms out to the boxes holding the focus and back in to the box zoomed out from; from a project to models without one, the project's most read table. URL: `level`, `focus` or `in`. The line and shape legend only at the model level. 55-project demo: `sales_core` at the project level shows its 11 projects; its 17 datasets open at `auto (2)` with 59 of 65 datasets; display 5 to 15 ms. *Tests*: structural checks of the template (switch, levels, multi-start walk, pill, zoom, URL); checked in Chrome on the fixtures and the demo (levels, pill, zoom out and back in, Back / Forward, hidden projects).
- [x] **T104 — Start on the lineage of all projects.** The start screen (search in the middle, island map then entry points in the prototype) is replaced by the lineage of all projects: every linked project as at the project level, producers on the left and readers to the right (layers, each in the order of what it reads, which limits crossings), islands one under the other, the unlinked projects in a grid underneath; a click on a project opens its lineage. The search stays in the toolbar; an empty search lists the tables read by the most projects (`most_read`). The level switch stays visible, on Projects (the other levels need a focus, greyed), so the toolbar does not change shape. 55-project demo: 42 linked projects in 3 layers, 13 unlinked underneath; fixtures: `upstream → downstream`. *Tests*: no start screen, overview, switch on Projects, default suggestions; checked in Chrome (click a project, empty search, arrow keys and Enter).
- [x] **T105 — One view, as a graph or a table.** The Table and Graph views showed the project and dataset levels (T103) again, with other gestures and other controls (free-text filter, focus chip, consumer depth, their own level selector). They are removed: a `Graph | Table` switch shows the current lineage as a table (one row per box, sortable, a click centers it; with nothing focused, the links between projects with their number of tables). The toolbar is one row: the level switch, the search growing in the middle and, on the right, direction, depth and display; the counts move next to the legend, so the row keeps its balance at every width. An older link to `view=table` or `view=graph` opens the lineage of all projects. Removed with them: the consumer depth (`cdepth`), the free-text filter, the focus chip and the expandable rows (the dataset level and its tables cover them). The project box keeps the database on hover. Checked on the 55-project demo and the fixtures: the table of the 42 links between projects, then a project, its 17 datasets, one of them and its 171 models, in both displays; Back and Forward, older links, legend toggles; one toolbar row at 1400 and 1024 px, two at 820, the legend kept on a phone. *Tests*: no Table or Graph view (nor their filter, level, consumer depth, focus chip), the display switch and its two tables, the display in the URL, two toolbar rows with the counts on the second.
- [x] **T106 — The path of the focus in the search field.** The search field showed the focus as a label (`table_1463 (sales_core)`, `finance_core · 17 datasets`): what is shown, not where it sits, and zooming out needed the level switch. Out of editing, it shows the path instead: project (in its color) › dataset › box; each part zooms out to it, a click elsewhere edits the search (text selected, entry points listed). A pick leaves the field, which then shows where the lineage opened. Checked on the 55-project demo: `sales_core › schema_008 › table_1463`, its parts zoom out to the dataset then the project and the switch comes back to the table; `finance_core › 17 datasets`; `external › db_003.schema_017 › table_1637` (no zoom); a long name truncated at 1024 px. *Tests*: the path element, hidden while editing, its parts zooming out, drawn with the lineage.
- [x] **T107 — The search finds projects and datasets.** With three levels, the search still knew only the boxes of the model level: a project or a dataset was reached through one of its models, then the level switch. It now lists the matching projects and datasets too (on an equal text match, projects first, then datasets, then tables), and a pick opens the lineage at their level. A dataset matches by its name or its project's, so typing a project lists it, then its datasets. Checked on the 55-project demo: `sales` gives the three `sales_*` projects then the datasets of `sales_core`; a dataset opens `sales_core › schema_001`, `finance_ledger` + Enter its project lineage, `table_1463` still its three tables. *Tests*: the placeholder, the project and dataset entries, a pick opening their level.

## V2 — to be scoped later

- [~] **Define the deployment target** — Cloud Run job triggered by Airflow (see M17, M18, `docs/deployment.md`).
- [~] Read and write on object storage behind the existing ports (GCS, S3, Azure…), with no dependency in the core. *Manifest reading on GCS: see M11; writing outputs on GCS: see M17; other providers remain open.*
- [ ] Versioning convention for manifests and outputs (`<run-or-commit>`).
- [~] Container image and triggering (manual, CI/CD, then event-driven). *Image and release: see M18.*
- [ ] Column-level lineage; full web application (server-side, persistent views).

## Ideas — data governance backend (not scheduled, to be scoped)

**Positioning**: not a governance platform. A cross-project lineage resolution engine that feeds existing governance tools (DataHub, OpenMetadata, Collibra, Purview, Atlan…). The HTML views stay a debug / review tool. Each idea needs a SPEC.md update before any code.

- [ ] **I1 — OpenLineage export.** New `LineageWriter`, no change to the core. Mapping: model → job, relation → dataset (namespace = warehouse, name = `database.schema.table`, from `RelationKey`). `producer → source → consumer` = one dataset shared by two jobs of different projects. Match method / status / reason carried by a custom facet. Open question: the graph is static, so emit synthetic events or dataset facets only.
- [ ] **I2 — Native connectors** (DataHub / OpenMetadata) if OpenLineage is not enough.
- [ ] **I3 — Stable API.** Versioned contract on top of `graph.json` (REST or GraphQL) once V2 has a server.
- [ ] **I4 — Persistence and history.** Versioned graphs, diff between runs, override history.
- [ ] **I5 — Validation workflow.** Move a candidate/pending link to confirmed by a data owner, with rights and audit trail.
- [ ] **I6 — Governance metadata.** Keep owners, tags, groups, descriptions and `meta` from manifests (PII / GDPR impact analysis).
- [ ] **I7 — Consumers (users) in the chain.**
  - Exposures (first step, no new input): dbt `exposures` (dashboard, notebook, ml, application; owner, url, maturity, depends_on) become a node type `exposure` linked to the models they read.
  - People / teams: `owner` / `group` as attributes (I6), then optional owner nodes.
  - Actual usage (later, optional): query-log or BI usage imported from a file, with no warehouse access in the core (SPEC §9).
- [ ] **I8 — Column-level lineage** (already in V2).

## Open points

1. **Relation case sensitivity**: strict comparison (proposed — BigQuery is case-sensitive on datasets and tables) or case-insensitive?
2. ~~Open source **license**~~ — decided: MIT (see `LICENSE`).
3. **Dropped dependency warnings**: `ParsedManifest.warnings` is computed by the parser and discarded by both readers (only tests read it). Surface it in the report (SPEC first) or remove it?
4. **`traverse` (Python) vs `walk` (JS)**: `traverse` and `Direction` are called by tests only; the JS in the template is what runs and has no test. Keep `traverse` as the tested reference (as AGENTS.md says), or drop it?
5. **`|` in view keys**: `graph_view.html` builds keys such as `P|project|dataset` and splits them on `|`; a project or dataset name containing `|` would break focus and the URL hash. Escape the separator (changes the hash format) or reject such names in the config?
6. **Unused config fields**: `environment` and `overrides[].status` are parsed and validated but never used. Use them (e.g. `environment` in the report), or document them as reserved?
7. **Local write errors**: only `OutputWriteError` gives exit code `3`; `write_text` does not convert `OSError`, so an unwritable local `--out` ends in a traceback (read from the code, not reproduced). Should local failures also exit `3`?
8. **`MatchReport` name**: it now also carries manifest errors, cycles and the project view. Rename (e.g. `LineageReport`) or keep?
9. ~~**Same-table nodes in the lineage view**~~ — decided: merge `exact` matches into one box (T87).
10. ~~**Pinned project colors**~~ — decided: not now. Fixing a project color in the YAML config is done only if a user asks for it.
