"""Slim and pseudonymize dbt manifests into lineage-only fixtures.

    python tools/anonymize_manifest.py --mapping private/mapping.json \
        --manifest private/a_manifest.json tests/fixtures/manifests/project_a.json \
        --manifest private/b_manifest.json tests/fixtures/manifests/project_b.json

One mapping is shared by every manifest of a run and stored at --mapping (keep it in
private/), so relations shared across manifests stay shared and reruns are stable.
"""

import argparse
import json
import re
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

_PHYSICAL_TYPES = ("model", "seed", "snapshot")
_NODE_FIELDS = (
    "unique_id",
    "resource_type",
    "name",
    "database",
    "schema",
    "alias",
    "relation_name",
)
_SOURCE_FIELDS = (
    "unique_id",
    "resource_type",
    "name",
    "source_name",
    "database",
    "schema",
    "identifier",
    "relation_name",
)
_PREFIXES = {
    "project": "project",
    "database": "db",
    "schema": "schema",
    "table": "table",
    "source": "source",
}
# Models, aliases and identifiers share one category so a producer and its sources stay equal.
_FIELD_CATEGORIES = {
    "database": "database",
    "schema": "schema",
    "name": "table",
    "alias": "table",
    "identifier": "table",
    "source_name": "source",
}
_SEGMENT = re.compile(r'^([`"\[]?)([^`"\[\]]+)([`"\]]?)$')


class Pseudonymizer:
    def __init__(self, mapping: Mapping[str, Mapping[str, str]] | None = None) -> None:
        self._mapping = {
            category: dict((mapping or {}).get(category, {})) for category in _PREFIXES
        }

    def __call__(self, category: str, value: str) -> str:
        known = self._mapping[category]
        if value not in known:
            known[value] = f"{_PREFIXES[category]}_{len(known) + 1:03d}"
        return known[value]

    def mapping(self) -> dict[str, dict[str, str]]:
        return {category: dict(sorted(known.items())) for category, known in self._mapping.items()}

    def node_id(self, unique_id: str) -> str:
        parts = unique_id.split(".")
        if parts[0] == "source" and len(parts) >= 4:
            return ".".join(
                [
                    parts[0],
                    self("project", parts[1]),
                    self("source", parts[2]),
                    self("table", ".".join(parts[3:])),
                ]
            )
        if len(parts) >= 3:
            return ".".join(
                [parts[0], self("project", parts[1]), self("table", ".".join(parts[2:]))]
            )
        return self("table", unique_id)

    def relation_name(self, relation_name: str) -> str:
        segments = relation_name.split(".")
        matches = [_SEGMENT.match(segment) for segment in segments]
        if len(segments) != 3 or not all(matches):
            return self("table", relation_name)
        rebuilt = []
        for category, match in zip(("database", "schema", "table"), matches, strict=True):
            assert match is not None
            opening, value, closing = match.groups()
            rebuilt.append(f"{opening}{self(category, value)}{closing}")
        return ".".join(rebuilt)


def slim_manifest(manifest: Mapping[str, Any]) -> dict[str, Any]:
    """Keep only the fields needed for lineage."""
    return {
        "metadata": {},
        "nodes": {
            unique_id: _slim_node(raw)
            for unique_id, raw in _items(manifest, "nodes")
            if isinstance(raw, dict) and raw.get("resource_type") in _PHYSICAL_TYPES
        },
        "sources": {
            unique_id: _pick(raw, _SOURCE_FIELDS)
            for unique_id, raw in _items(manifest, "sources")
            if isinstance(raw, dict)
        },
    }


def pseudonymize_manifest(slim: Mapping[str, Any], pseudonymize: Pseudonymizer) -> dict[str, Any]:
    """Replace every name of a slimmed manifest; reuse one Pseudonymizer for all manifests."""
    result: dict[str, Any] = {"metadata": {}}
    for section in ("nodes", "sources"):
        result[section] = {
            pseudonymize.node_id(unique_id): _pseudonymize_entry(raw, pseudonymize)
            for unique_id, raw in sorted(slim[section].items())
        }
    return result


def _items(manifest: Mapping[str, Any], key: str) -> list[tuple[str, Any]]:
    value = manifest.get(key)
    return list(value.items()) if isinstance(value, dict) else []


def _pick(raw: Mapping[str, Any], fields: Sequence[str]) -> dict[str, Any]:
    return {field: raw[field] for field in fields if field in raw}


def _slim_node(raw: Mapping[str, Any]) -> dict[str, Any]:
    slim = _pick(raw, _NODE_FIELDS)
    config = raw.get("config")
    if isinstance(config, dict) and "materialized" in config:
        slim["config"] = {"materialized": config["materialized"]}
    depends_on = raw.get("depends_on")
    if isinstance(depends_on, dict) and "nodes" in depends_on:
        slim["depends_on"] = {"nodes": depends_on["nodes"]}
    return slim


def _pseudonymize_entry(raw: Mapping[str, Any], pseudonymize: Pseudonymizer) -> dict[str, Any]:
    result: dict[str, Any] = {}
    for key in sorted(raw):
        value = raw[key]
        if key == "unique_id" and isinstance(value, str):
            result[key] = pseudonymize.node_id(value)
        elif key == "relation_name" and isinstance(value, str):
            result[key] = pseudonymize.relation_name(value)
        elif key == "depends_on" and isinstance(value, dict):
            nodes = value.get("nodes")
            result[key] = {
                "nodes": [pseudonymize.node_id(n) for n in nodes if isinstance(n, str)]
                if isinstance(nodes, list)
                else None
            }
        elif key in _FIELD_CATEGORIES and isinstance(value, str):
            result[key] = pseudonymize(_FIELD_CATEGORIES[key], value)
        else:
            result[key] = value
    return result


def _dump(path: Path, data: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(
        json.dumps(data, indent=2, sort_keys=True) + "\n", encoding="utf-8", newline="\n"
    )


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Slim and pseudonymize dbt manifests")
    parser.add_argument("--mapping", type=Path, required=True, help="Mapping file (in private/)")
    parser.add_argument(
        "--manifest",
        nargs=2,
        action="append",
        required=True,
        metavar=("INPUT", "OUTPUT"),
        help="Manifest to anonymize and where to write the fixture (repeatable)",
    )
    args = parser.parse_args(argv)

    known = json.loads(args.mapping.read_text("utf-8")) if args.mapping.exists() else None
    pseudonymize = Pseudonymizer(known)
    for source, target in args.manifest:
        slim = slim_manifest(json.loads(Path(source).read_text("utf-8")))
        _dump(Path(target), pseudonymize_manifest(slim, pseudonymize))
    _dump(args.mapping, pseudonymize.mapping())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
