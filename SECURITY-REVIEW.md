# Security review

Scope: whole repository (no pending code change). No findings.

## Checked

- **Client data**: `private/` is Git-ignored; `.dockerignore` is an allowlist.
- **Secrets**: none in code, workflows or image; GCS via ADC / workload identity only (`docs/deployment.md`).
- **Untrusted input**: `yaml.safe_load` only; no `eval`, `pickle`, `subprocess` or shell in `src/`.
- **HTML outputs**: `report_html.py` escapes values with `html.escape`; `graph_view.html` passes dynamic `innerHTML` values through `esc()`; embedded JSON escapes `<`; no external URL/CDN (only SVG/GraphML namespace constants).
- **IAM**: bucket-level roles, no `storage.admin`.
- **Image / CI**: non-root uid 10001, config not baked in, `contents: read` (release adds `packages: write`), only `GITHUB_TOKEN`, no `pull_request_target`, `uv sync --locked`.
- **Validation**: pytest (190 passed), ruff check, ruff format --check, mypy all green.

## Notes

- Table headers in `graph_view_html.py` (`c[0]`) are inserted unescaped, but they are static literals, not manifest-derived.
- Workflow actions are pinned to major tags, not commit SHAs.
