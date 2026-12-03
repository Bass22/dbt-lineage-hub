# Deployment

Target: a **Cloud Run job** triggered by **Airflow**, reading manifests from GCS and publishing the outputs to GCS. The tool is a batch CLI; there is no server.

## Image

```bash
docker build -t dbt-lineage-hub .
docker run --rm dbt-lineage-hub build --help
# local run, config and manifests mounted read-only, outputs written to ./out
docker run --rm -v "$PWD:/work/in:ro" -v "$PWD/out:/work/out" dbt-lineage-hub \
  build --config /work/in/config.yml --out /work/out
```

- Base `python:3.12-slim`, multi-stage build with uv (`uv sync --locked --no-dev --no-editable --extra gcs`): no dev dependency, no test, no `private/` (excluded by `.dockerignore`).
- Runs as a non-root user (uid `10001`); `ENTRYPOINT` is `dbt-lineage-hub`, so the arguments are only `build --config … --out …`.
- The config is **never** baked into the image: mount it (Cloud Run volume from a bucket or secret manager volume) or pass it from the caller. Relative manifest paths in the config resolve against the config file location.
- No credentials in the image: ADC from the Cloud Run service account.

### Cloud Run job

```bash
gcloud run jobs create dbt-lineage-hub \
  --image ghcr.io/<owner>/dbt-lineage-hub:<tag> \
  --service-account <job-service-account> \
  --args=build,--config,/config/config.yml,--out,gs://<output-bucket>/lineage/latest
```

Cloud Run cannot pull from GHCR directly: use an Artifact Registry remote repository for `ghcr.io`, or copy the image to Artifact Registry. In Airflow, override the last `--args` entry per run (`CloudRunExecuteJobOperator` with `overrides`) to set the prefix, for example `gs://<output-bucket>/lineage/{{ ds }}`.

## Release

1. Bump `version` in `pyproject.toml` to the release number (for example `0.2.0`), run `uv lock`, and commit both files to `main`. The tag must match this version.
2. `main` is green (CI builds the image on every pull request without pushing it).
3. Tag and push: `git tag v0.2.0 && git push origin v0.2.0`.
4. `.github/workflows/release.yml` builds and pushes `ghcr.io/<owner>/dbt-lineage-hub:v0.2.0` and `:latest` using only `GITHUB_TOKEN`.
5. The package is private by default; keep it private (the repository is private) and grant read access to whoever mirrors it.

## Command

```bash
dbt-lineage-hub build --config config.yml --out gs://<output-bucket>/lineage/<run>
```

- Manifests: `gs://` URIs in the config (see README, "Manifest locations").
- Outputs: the six files (`graph.json`, `report.json`, `edges.csv`, `graph.graphml`, `report.html`, `graph_view.html`) are rendered locally, then uploaded under the prefix. Nothing is uploaded if rendering fails. Existing objects with the same name are overwritten.
- The tool defines no versioning convention: the caller chooses the prefix, for example `gs://<bucket>/lineage/{{ ds }}` in Airflow (one folder per run) or a fixed `lineage/latest`.
- Needs the `gcs` extra (`google-cloud-storage`).

## Authentication

Application Default Credentials only: the Cloud Run job runs as a dedicated service account (workload identity). **No key file, no secret** in the config, the image or Airflow variables.

## Permissions

Grant roles at **bucket** level, not project level, to one dedicated service account for the job.

| Resource | Identity | Role | Why |
|---|---|---|---|
| Manifest buckets | Job service account | `roles/storage.objectViewer` | Read `manifest.json` (`storage.objects.get`) |
| Output bucket | Job service account | `roles/storage.objectUser` | Create and overwrite the six outputs (`storage.objects.create`, `storage.objects.delete`) |
| Config bucket (only if the config is mounted from a bucket) | Job service account | `roles/storage.objectViewer` | Read the YAML config |
| Cloud Run job | Airflow service account | `roles/run.invoker` | Trigger the job |
| Job service account | Airflow service account | `roles/iam.serviceAccountUser` | Allow Airflow to run the job as that account |
| Output bucket | People or groups reading the views | `roles/storage.objectViewer` (or IAP in front of the bucket) | Open `graph_view.html` and `report.html` |

Rules:

- No `roles/storage.admin`, no project-level storage role.
- `roles/storage.objectCreator` alone is **not enough**: it cannot overwrite an existing object. Use `objectUser`, or write each run under a new prefix and keep `objectCreator`.
- The job service account needs no right on BigQuery or any warehouse: the tool never touches data.

## Exit codes and Airflow

| Code | Meaning | Outputs published | Suggested Airflow behavior |
|---|---|---|---|
| `0` | Success | yes | Task succeeds |
| `1` | At least one `manifest_error` (other projects still processed) | yes | Alert; fail the task if a complete lineage is required |
| `2` | Invalid config or invalid `--out` | no | Fail, do not retry (configuration problem) |
| `3` | Outputs could not be written (access denied, bucket not found, network) | no | Fail; retry only for network errors |

A summary and each error are printed on stderr, which Cloud Run sends to Cloud Logging.

## Data sensitivity

The outputs contain the real project, dataset and table names. Keep the output bucket private, with uniform bucket-level access and no public or `allUsers` binding.
