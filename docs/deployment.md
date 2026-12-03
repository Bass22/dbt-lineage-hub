# Deployment

Target: a **Cloud Run job** triggered by **Airflow**, reading manifests from GCS and publishing the outputs to GCS. The tool is a batch CLI; there is no server. The container image is a later task (backlog V2).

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
