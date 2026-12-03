"""Loading and validation of the YAML configuration into a LineageConfig."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import yaml

from .gcs_manifest_reader import GCS_SCHEME, split_gcs_uri

SUPPORTED_VERSION = 1
_CONFIRMED = "confirmed"


class ConfigError(ValueError):
    pass


@dataclass(frozen=True, slots=True)
class ProjectConfig:
    name: str
    manifest: str


@dataclass(frozen=True, slots=True)
class MatchingConfig:
    allow_unique_database_table_candidate: bool = False


@dataclass(frozen=True, slots=True)
class OverrideConfig:
    consumer_project: str
    source_unique_id: str
    producer_project: str
    producer_unique_id: str
    reason: str = ""
    status: str = _CONFIRMED


@dataclass(frozen=True, slots=True)
class LineageConfig:
    version: int
    projects: tuple[ProjectConfig, ...]
    environment: str | None = None
    matching: MatchingConfig = field(default_factory=MatchingConfig)
    overrides: tuple[OverrideConfig, ...] = ()


def load_config(path: Path) -> LineageConfig:
    try:
        content = path.read_text(encoding="utf-8")
    except OSError as error:
        raise ConfigError(f"Cannot read config {path}: {error}") from error
    return parse_config(content)


def parse_config(content: str) -> LineageConfig:
    try:
        raw = yaml.safe_load(content)
    except yaml.YAMLError as error:
        raise ConfigError(f"Invalid YAML: {error}") from error
    root = _mapping(raw, "config", required={"version", "projects"})
    _check_keys(root, "config", {"version", "environment", "projects", "matching", "overrides"})

    version = root["version"]
    if isinstance(version, bool) or version != SUPPORTED_VERSION:
        raise ConfigError(f"Unsupported config version {version!r} (expected {SUPPORTED_VERSION})")

    environment = root.get("environment")
    if environment is not None:
        environment = _string(environment, "environment")

    projects = _parse_projects(root["projects"])
    overrides = _parse_overrides(root.get("overrides"))
    matching = _parse_matching(root.get("matching"))
    return LineageConfig(SUPPORTED_VERSION, projects, environment, matching, overrides)


def _parse_projects(raw: Any) -> tuple[ProjectConfig, ...]:
    items = _list(raw, "projects")
    projects: list[ProjectConfig] = []
    seen: set[str] = set()
    for index, item in enumerate(items):
        where = f"projects[{index}]"
        entry = _mapping(item, where, required={"name", "manifest"})
        _check_keys(entry, where, {"name", "manifest"})
        name = _string(entry["name"], f"{where}.name")
        if name in seen:
            raise ConfigError(f"Duplicate project {name!r}")
        seen.add(name)
        manifest = _string(entry["manifest"], f"{where}.manifest")
        if manifest.startswith(GCS_SCHEME) and not split_gcs_uri(manifest):
            raise ConfigError(
                f"{where}.manifest: invalid GCS URI {manifest!r} (expected gs://bucket/object)"
            )
        projects.append(ProjectConfig(name, manifest))
    return tuple(projects)


def _parse_matching(raw: Any) -> MatchingConfig:
    if raw is None:
        return MatchingConfig()
    entry = _mapping(raw, "matching", required=set())
    _check_keys(entry, "matching", {"allow_unique_database_table_candidate"})
    flag = entry.get("allow_unique_database_table_candidate", False)
    if not isinstance(flag, bool):
        raise ConfigError("matching.allow_unique_database_table_candidate must be a boolean")
    return MatchingConfig(flag)


def _parse_overrides(raw: Any) -> tuple[OverrideConfig, ...]:
    if raw is None:
        return ()
    required = {"consumer_project", "source_unique_id", "producer_project", "producer_unique_id"}
    overrides: list[OverrideConfig] = []
    for index, item in enumerate(_list(raw, "overrides")):
        where = f"overrides[{index}]"
        entry = _mapping(item, where, required=required)
        _check_keys(entry, where, required | {"status", "reason"})
        status = entry.get("status", _CONFIRMED)
        if status != _CONFIRMED:
            raise ConfigError(f"{where}.status must be {_CONFIRMED!r}, got {status!r}")
        values = {key: _string(entry[key], f"{where}.{key}") for key in sorted(required)}
        reason = entry.get("reason")
        values["reason"] = "" if reason is None else _string(reason, f"{where}.reason", False)
        overrides.append(OverrideConfig(**values))
    return tuple(overrides)


def _mapping(raw: Any, where: str, *, required: set[str]) -> Mapping[str, Any]:
    if not isinstance(raw, Mapping):
        raise ConfigError(f"{where} must be a mapping")
    missing = sorted(required - raw.keys())
    if missing:
        raise ConfigError(f"{where}: missing field {missing[0]!r}")
    return raw


def _list(raw: Any, where: str) -> list[Any]:
    if not isinstance(raw, list):
        raise ConfigError(f"{where} must be a list")
    return raw


def _check_keys(entry: Mapping[str, Any], where: str, allowed: set[str]) -> None:
    unknown = sorted(str(key) for key in entry if key not in allowed)
    if unknown:
        raise ConfigError(f"{where}: unknown key {unknown[0]!r}")


def _string(raw: Any, where: str, non_empty: bool = True) -> str:
    if not isinstance(raw, str) or (non_empty and not raw.strip()):
        raise ConfigError(f"{where} must be {'a non-empty ' if non_empty else 'a '}string")
    return raw
