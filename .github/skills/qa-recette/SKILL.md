---
name: qa-recette
description: Acceptance check (recette) of dbt-lineage-hub on anonymized fixtures. Use before closing a task that changes matching, outputs, CLI or graph_view.html.
---

# QA / recette

Use only fixtures from `tests/fixtures/manifests/` (never `private/` or client data).

1. `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy` — all green.
2. Run `uv run dbt-lineage-hub build --config <config> --out <dir>` twice (two dirs); outputs must be byte-identical.
3. Check against SPEC §8 what the task touches:
   - model → model dependencies kept; same-named sources with different tables stay distinct;
   - exact match on the full relation only; "different schemas" case: candidate listed, no edge unless override or `allow_unique_database_table_candidate: true` (`candidate`/`pending`);
   - a source is never linked to a producer of its own project;
   - overrides (`configured`/`confirmed`) take precedence; invalid ones give `invalid_override`;
   - a failing manifest gives `manifest_error`, other projects still processed, exit code `1` (`2` for invalid config).
4. If `graph_view.html` changed: single file, no external URL/CDN, data embedded with `<` escaped, Python `traverse` and template JS in sync.
5. Report: what was checked, what failed, which T-number. Do not fix unrelated issues; list them.
