import importlib.util
import json
from pathlib import Path
from typing import Any

TOOL = Path(__file__).resolve().parents[2] / "tools" / "anonymize_manifest.py"
_spec = importlib.util.spec_from_file_location("anonymize_manifest", TOOL)
assert _spec is not None and _spec.loader is not None
tool: Any = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(tool)

RAW: dict[str, Any] = {
    "metadata": {"project_name": "acme_secret", "adapter_type": "bigquery"},
    "macros": {"macro.acme_secret.m": {"macro_sql": "select 1"}},
    "nodes": {
        "model.acme_secret.orders": {
            "unique_id": "model.acme_secret.orders",
            "resource_type": "model",
            "name": "orders",
            "database": "acme-db",
            "schema": "acme_mart",
            "alias": "orders_v",
            "relation_name": "`acme-db`.`acme_mart`.`orders_v`",
            "description": "Acme revenue per client",
            "raw_code": "select * from secret",
            "path": "marts/orders.sql",
            "columns": {"client": {}},
            "config": {"materialized": "table", "schema": None, "tags": ["x"]},
            "depends_on": {"nodes": ["source.acme_secret.raw.clients", "seed.acme_secret.codes"]},
        },
        "seed.acme_secret.codes": {
            "unique_id": "seed.acme_secret.codes",
            "resource_type": "seed",
            "name": "codes",
            "database": "acme-db",
            "schema": "acme_mart",
            "depends_on": {"nodes": None},
        },
        "test.acme_secret.not_null": {
            "unique_id": "test.acme_secret.not_null",
            "resource_type": "test",
        },
    },
    "sources": {
        "source.acme_secret.raw.clients": {
            "unique_id": "source.acme_secret.raw.clients",
            "resource_type": "source",
            "name": "clients",
            "source_name": "raw",
            "database": "acme-db",
            "schema": "acme_raw",
            "identifier": "orders_v",
            "relation_name": "`acme-db`.`acme_raw`.`orders_v`",
            "description": "private",
            "loader": "x",
        }
    },
}


def _slim() -> dict[str, Any]:
    result: dict[str, Any] = tool.slim_manifest(RAW)
    return result


def _anonymized(raw: dict[str, Any], pseudo: Any) -> dict[str, Any]:
    result: dict[str, Any] = tool.pseudonymize_manifest(tool.slim_manifest(raw), pseudo)
    return result


def test_slim_keeps_only_lineage_fields() -> None:
    slim = _slim()

    assert set(slim) == {"metadata", "nodes", "sources"}
    assert slim["metadata"] == {}
    assert set(slim["nodes"]) == {"model.acme_secret.orders", "seed.acme_secret.codes"}
    model = slim["nodes"]["model.acme_secret.orders"]
    assert set(model) == {
        "unique_id",
        "resource_type",
        "name",
        "database",
        "schema",
        "alias",
        "relation_name",
        "config",
        "depends_on",
    }
    assert model["config"] == {"materialized": "table"}
    assert model["depends_on"] == {
        "nodes": ["source.acme_secret.raw.clients", "seed.acme_secret.codes"]
    }
    assert slim["nodes"]["seed.acme_secret.codes"]["depends_on"] == {"nodes": None}
    source = slim["sources"]["source.acme_secret.raw.clients"]
    assert "description" not in source and "loader" not in source
    assert source["identifier"] == "orders_v"


def test_pseudonymization_is_deterministic() -> None:
    first = _anonymized(RAW, tool.Pseudonymizer())
    second = _anonymized(RAW, tool.Pseudonymizer())

    assert json.dumps(first, sort_keys=True) == json.dumps(second, sort_keys=True)


def test_no_original_name_survives() -> None:
    text = json.dumps(_anonymized(RAW, tool.Pseudonymizer()))

    for term in ("acme", "orders", "clients", "codes", "raw"):
        assert term not in text


def test_structure_and_quoting_are_preserved() -> None:
    result = _anonymized(RAW, tool.Pseudonymizer())

    model = next(m for m in result["nodes"].values() if m["resource_type"] == "model")
    assert model["relation_name"].startswith("`db_001`.`schema_001`.`table_")
    assert model["config"] == {"materialized": "table"}
    declared = model["depends_on"]["nodes"]
    assert set(declared) == set(result["sources"]) | {
        k for k, v in result["nodes"].items() if v["resource_type"] == "seed"
    }


def test_a_relation_shared_by_two_manifests_stays_shared() -> None:
    pseudo = tool.Pseudonymizer()
    producer = _anonymized(RAW, pseudo)
    consumer_raw = {
        "metadata": {},
        "nodes": {},
        "sources": {
            "source.other_client.ext.feed": {
                "unique_id": "source.other_client.ext.feed",
                "resource_type": "source",
                "name": "feed",
                "source_name": "ext",
                "database": "acme-db",
                "schema": "acme_mart",
                "identifier": "orders_v",
                "relation_name": "`acme-db`.`acme_mart`.`orders_v`",
            }
        },
    }
    consumer = _anonymized(consumer_raw, pseudo)

    produced = next(m for m in producer["nodes"].values() if m["resource_type"] == "model")
    (source,) = consumer["sources"].values()
    assert source["relation_name"] == produced["relation_name"]
    assert source["identifier"] == produced["alias"]


def test_mapping_round_trips_and_keeps_pseudonyms_stable() -> None:
    pseudo = tool.Pseudonymizer()
    first = _anonymized(RAW, pseudo)

    reloaded = tool.Pseudonymizer(json.loads(json.dumps(pseudo.mapping())))

    assert _anonymized(RAW, reloaded) == first


def test_unparseable_relation_name_is_still_replaced() -> None:
    pseudo = tool.Pseudonymizer()

    assert "weird" not in pseudo.relation_name("weird.relation")


def test_cli_writes_fixtures_and_mapping(tmp_path: Path) -> None:
    source, target, mapping = tmp_path / "in.json", tmp_path / "out" / "f.json", tmp_path / "m.json"
    source.write_text(json.dumps(RAW))

    code = tool.main(["--mapping", str(mapping), "--manifest", str(source), str(target)])

    assert code == 0
    written = target.read_text("utf-8")
    assert written.endswith("}\n") and "acme" not in written
    assert "acme-db" in json.loads(mapping.read_text("utf-8"))["database"]
    first = target.read_bytes()
    tool.main(["--mapping", str(mapping), "--manifest", str(source), str(target)])
    assert target.read_bytes() == first
