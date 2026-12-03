from pathlib import Path

import pytest

from dbt_lineage_hub.adapters.yaml_config import (
    ConfigError,
    LineageConfig,
    MatchingConfig,
    OverrideConfig,
    ProjectConfig,
    load_config,
    parse_config,
)

SPEC_EXAMPLE = """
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
"""

MINIMAL = """
version: 1
projects:
  - name: a
    manifest: a.json
"""

OVERRIDE = """
version: 1
projects:
  - name: a
    manifest: a.json
overrides:
  - consumer_project: a
    source_unique_id: source.a.x
    producer_project: b
    producer_unique_id: model.b.x
"""


def test_spec_example() -> None:
    assert parse_config(SPEC_EXAMPLE) == LineageConfig(
        version=1,
        environment="prod",
        projects=(
            ProjectConfig("upstream_project", "manifests/upstream_project/manifest.json"),
            ProjectConfig("consumer_project", "manifests/consumer_project/manifest.json"),
        ),
        matching=MatchingConfig(allow_unique_database_table_candidate=False),
        overrides=(
            OverrideConfig(
                consumer_project="consumer_project",
                source_unique_id="source.consumer_project.exposed.fact_kpi",
                producer_project="upstream_project",
                producer_unique_id="model.upstream_project.fact_kpi",
                reason="Validated by the data owner",
                status="confirmed",
            ),
        ),
    )


def test_defaults() -> None:
    config = parse_config(MINIMAL)
    assert config.environment is None
    assert config.matching == MatchingConfig(allow_unique_database_table_candidate=False)
    assert config.overrides == ()


def test_override_defaults() -> None:
    override = parse_config(OVERRIDE).overrides[0]
    assert override.status == "confirmed"
    assert override.reason == ""


def test_candidate_flag_enabled() -> None:
    content = MINIMAL + "matching:\n  allow_unique_database_table_candidate: true\n"
    assert parse_config(content).matching.allow_unique_database_table_candidate is True


def test_load_config_from_file(tmp_path: Path) -> None:
    path = tmp_path / "lineage.yaml"
    path.write_text(MINIMAL, encoding="utf-8")
    assert load_config(path).projects == (ProjectConfig("a", "a.json"),)


def test_load_config_missing_file(tmp_path: Path) -> None:
    with pytest.raises(ConfigError, match="Cannot read config"):
        load_config(tmp_path / "absent.yaml")


def test_gcs_uri_and_local_path_accepted() -> None:
    content = (
        "version: 1\nprojects:\n"
        "  - {name: a, manifest: 'gs://bucket/dbt/a/manifest.json'}\n"
        "  - {name: b, manifest: b.json}\n"
    )
    assert parse_config(content).projects == (
        ProjectConfig("a", "gs://bucket/dbt/a/manifest.json"),
        ProjectConfig("b", "b.json"),
    )


@pytest.mark.parametrize("uri", ["gs://", "gs://bucket", "gs://bucket/", "gs:///object.json"])
def test_invalid_gcs_uri(uri: str) -> None:
    content = f"version: 1\nprojects:\n  - {{name: a, manifest: '{uri}'}}\n"
    with pytest.raises(ConfigError, match=r"projects\[0\]\.manifest: invalid GCS URI"):
        parse_config(content)


@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("a: [", "Invalid YAML"),
        ("- 1", "config must be a mapping"),
        ("projects: []", "missing field 'version'"),
        ("version: 1", "missing field 'projects'"),
        ("version: 2\nprojects: []", "Unsupported config version 2"),
        ("version: true\nprojects: []", "Unsupported config version True"),
        ("version: 1\nprojects: x", "projects must be a list"),
        ("version: 1\nprojects: []\nextra: 1", "unknown key 'extra'"),
        ("version: 1\nprojects:\n  - name: a", "projects[0]: missing field 'manifest'"),
        ("version: 1\nprojects:\n  - manifest: a.json", "projects[0]: missing field 'name'"),
        (
            "version: 1\nprojects:\n  - {name: a, manifest: a.json, path: x}",
            "projects[0]: unknown key 'path'",
        ),
        (
            "version: 1\nprojects:\n  - {name: a, manifest: a}\n  - {name: a, manifest: b}",
            "Duplicate project 'a'",
        ),
        ("version: 1\nprojects:\n  - {name: '', manifest: a.json}", "projects[0].name"),
        ("version: 1\nprojects: []\nmatching: {foo: 1}", "matching: unknown key 'foo'"),
        (
            "version: 1\nprojects: []\nmatching: {allow_unique_database_table_candidate: yes_}",
            "must be a boolean",
        ),
        ("version: 1\nprojects: []\noverrides: x", "overrides must be a list"),
        (
            "version: 1\nprojects: []\noverrides:\n  - {consumer_project: a}",
            "overrides[0]: missing field",
        ),
        (OVERRIDE + "    status: pending\n", "overrides[0].status must be 'confirmed'"),
        (OVERRIDE + "    note: x\n", "overrides[0]: unknown key 'note'"),
    ],
)
def test_invalid_config(content: str, message: str) -> None:
    with pytest.raises(ConfigError) as error:
        parse_config(content)
    assert message in str(error.value)
