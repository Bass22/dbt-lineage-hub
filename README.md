# dbt-lineage-hub

Centralized table-level lineage across several dbt projects, built from their `manifest.json` files. See [SPEC.md](SPEC.md) and [backlog.md](backlog.md).

## Usage

```bash
uv sync
uv run dbt-lineage-hub build --config config.yml --out out/
```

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

Reading from GCS needs the optional extra: `pip install dbt-lineage-hub[gcs]` (or `uv sync --extra gcs`). Authentication uses Application Default Credentials (`GOOGLE_APPLICATION_CREDENTIALS`, workload identity, `gcloud auth application-default login`); no secret goes in the config. An unreadable manifest becomes a `manifest_error` and exit code `1`; other projects are still processed. Writing outputs to GCS is not supported.
