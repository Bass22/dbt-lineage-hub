---
name: security-review
description: Security review of a change to dbt-lineage-hub (client data leaks, secrets, untrusted input, HTML outputs, GCS/IAM, image, CI, dependencies). Use before closing a task that touches fixtures, config, parsing, HTML outputs, GCS, the Dockerfile, workflows or dependencies.
---

# Security review

Scope: files changed by the current task. Review and report; fix only what the task introduced. Never quote the content of `private/` (denylist terms included) in the report.

1. **Client data**: no real manifest, project, dataset or table name in code, tests, docs, config examples or commit messages. Fixtures only from `tests/fixtures/manifests/`. `private/` stays in `.gitignore`; `.dockerignore` stays an allowlist.
2. **Secrets**: none in code, config examples, workflows or image. GCS auth through ADC / workload identity only: no key file, no credentials in the YAML.
3. **Untrusted input** (manifests, YAML config, `gs://` URIs, `--out`): `yaml.safe_load` only; no `eval`, `pickle`, `subprocess` or shell. Errors stay explicit (`ManifestError`, `ConfigError`, `ManifestReadError`, `OutputWriteError`) without dumping file content. Object names come from the validated URI and the fixed output names.
4. **HTML outputs**: every manifest-derived value is escaped. In `graph_view.html`, anything inserted with `innerHTML` goes through `esc()`, otherwise `textContent`; embedded JSON keeps `<` escaped. No external URL/CDN; no script in `report.html`.
5. **Cloud and IAM**: no cloud SDK in `domain` / `application`. Roles in `docs/deployment.md` stay bucket-level and least-privilege (no `storage.admin`). Outputs hold real names: private bucket only.
6. **Image and CI**: non-root user (uid 10001), config never baked into the image. Workflows keep minimal `permissions`, no secret other than `GITHUB_TOKEN`, no `pull_request_target`.
7. **Dependencies**: new ones justified and in the right group/extra, `uv.lock` updated, installs use `--locked`.
8. Finish with `uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`.
9. Report: findings by severity (blocker / to fix / note) with file and line, what was checked, which T-number. List pre-existing issues; do not fix them here.
