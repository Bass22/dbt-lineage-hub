import json
from typing import Any

import pytest

from dbt_lineage_hub.adapters.dbt_manifest import ManifestError, parse_manifest
from dbt_lineage_hub.domain.edge import Edge, EdgeKind
from dbt_lineage_hub.domain.ids import NodeId, ProjectId
from dbt_lineage_hub.domain.node import ResourceType
from dbt_lineage_hub.domain.relation import RelationKey

P = ProjectId("p")


def manifest(nodes: dict[str, Any] | None = None, sources: dict[str, Any] | None = None) -> str:
    return json.dumps({"metadata": {}, "nodes": nodes or {}, "sources": sources or {}})


def model(**overrides: Any) -> dict[str, Any]:
    return {
        "resource_type": "model",
        "name": "m",
        "database": "db",
        "schema": "sch",
        "config": {"materialized": "table"},
        **overrides,
    }


# T22
@pytest.mark.parametrize(
    ("content", "message"),
    [
        ("{not json", "Invalid JSON"),
        ("[]", "must be a JSON object"),
        (json.dumps({"nodes": {}, "sources": {}}), "'metadata'"),
        (json.dumps({"metadata": {}, "sources": {}}), "'nodes'"),
        (json.dumps({"metadata": {}, "nodes": {}}), "'sources'"),
        (json.dumps({"metadata": [], "nodes": {}, "sources": {}}), "'metadata' must be"),
        (json.dumps({"metadata": {}, "nodes": [], "sources": {}}), "'nodes' must be"),
        (json.dumps({"metadata": {}, "nodes": {}, "sources": 1}), "'sources' must be"),
    ],
)
def test_invalid_envelope(content: str, message: str) -> None:
    with pytest.raises(ManifestError, match=message):
        parse_manifest(P, content)


def test_unknown_top_level_keys_accepted() -> None:
    content = json.dumps({"metadata": {}, "nodes": {}, "sources": {}, "functions": {}})
    assert parse_manifest(P, content).lineage.nodes == ()


# T23
def test_each_physical_type_parsed_and_others_ignored() -> None:
    nodes = {
        "model.p.m": model(),
        "seed.p.s": model(resource_type="seed", name="s"),
        "snapshot.p.n": model(resource_type="snapshot", name="n"),
        "test.p.t": model(resource_type="test"),
        "operation.p.o": model(resource_type="operation"),
    }
    lineage = parse_manifest(P, manifest(nodes)).lineage
    types = {n.id.unique_id: n.resource_type for n in lineage.nodes}
    assert types == {
        "model.p.m": ResourceType.MODEL,
        "seed.p.s": ResourceType.SEED,
        "snapshot.p.n": ResourceType.SNAPSHOT,
    }
    assert lineage.nodes[0].materialized == "table"


# T24
def test_relation_name_first_with_quotes_stripped() -> None:
    node = model(relation_name="`a`.`b`.`c`")
    (parsed,) = parse_manifest(P, manifest({"model.p.m": node})).lineage.nodes
    assert parsed.relation == RelationKey("a", "b", "c")


def test_fallback_uses_alias_over_name_and_rendered_schema() -> None:
    node = model(alias="al", config={"schema": None, "materialized": "view"})
    (parsed,) = parse_manifest(P, manifest({"model.p.m": node})).lineage.nodes
    assert parsed.relation == RelationKey("db", "sch", "al")


def test_fallback_uses_name_without_alias() -> None:
    (parsed,) = parse_manifest(P, manifest({"model.p.m": model(alias=None)})).lineage.nodes
    assert parsed.relation == RelationKey("db", "sch", "m")


def test_ephemeral_without_relation_name_has_null_relation_when_fields_missing() -> None:
    node = {"resource_type": "model", "name": "e", "config": {"materialized": "ephemeral"}}
    (parsed,) = parse_manifest(P, manifest({"model.p.e": node})).lineage.nodes
    assert parsed.relation is None
    assert not parsed.is_physical_producer


def test_missing_fields_give_null_relation() -> None:
    (parsed,) = parse_manifest(P, manifest({"model.p.m": {"resource_type": "model"}})).lineage.nodes
    assert parsed.relation is None
    assert parsed.name == "model.p.m"


# T25
def test_source_uses_identifier_over_name() -> None:
    source = {"name": "n", "identifier": "tbl", "database": "db", "schema": "raw"}
    (parsed,) = parse_manifest(P, manifest(sources={"source.p.s.n": source})).lineage.nodes
    assert parsed.resource_type is ResourceType.SOURCE
    assert parsed.relation == RelationKey("db", "raw", "tbl")


def test_source_without_relation_name_falls_back_to_parts() -> None:
    source = {"name": "n", "database": "db", "schema": "raw"}
    (parsed,) = parse_manifest(P, manifest(sources={"source.p.s.n": source})).lineage.nodes
    assert parsed.relation == RelationKey("db", "raw", "n")


# T26
def test_declared_edges_and_dropped_dependencies() -> None:
    nodes = {
        "model.p.a": model(name="a"),
        "model.p.b": model(
            name="b",
            depends_on={"nodes": ["model.p.a", "source.p.s.x", "test.p.t", "model.p.ghost"]},
        ),
        "test.p.t": {"resource_type": "test"},
        "seed.p.s": model(resource_type="seed", depends_on={"nodes": None}),
        "model.p.c": model(depends_on=None),
        "model.p.d": model(),
    }
    sources = {"source.p.s.x": {"name": "x", "database": "d", "schema": "s"}}
    parsed = parse_manifest(P, manifest(nodes, sources))
    assert parsed.lineage.edges == (
        Edge(NodeId(P, "model.p.a"), NodeId(P, "model.p.b"), EdgeKind.DECLARED),
        Edge(NodeId(P, "source.p.s.x"), NodeId(P, "model.p.b"), EdgeKind.DECLARED),
    )
    assert len(parsed.warnings) == 2
    assert any("test.p.t" in w for w in parsed.warnings)
    assert any("model.p.ghost" in w for w in parsed.warnings)
