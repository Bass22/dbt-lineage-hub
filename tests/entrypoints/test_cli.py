import io
import json
from pathlib import Path

import pytest

from dbt_lineage_hub.entrypoints.cli import main

OUTPUTS = {
    "graph.json",
    "report.json",
    "edges.csv",
    "graph.graphml",
    "report.html",
    "graph_view.html",
}


def _manifest(path: Path, nodes: dict[str, object], sources: dict[str, object]) -> None:
    path.write_text(json.dumps({"metadata": {}, "nodes": nodes, "sources": sources}))


def _model(name: str) -> dict[str, object]:
    return {
        "resource_type": "model",
        "name": name,
        "relation_name": f"`db`.`sch`.`{name}`",
        "config": {"materialized": "table"},
        "depends_on": {"nodes": []},
    }


def _source(name: str) -> dict[str, object]:
    return {
        "resource_type": "source",
        "name": name,
        "source_name": "raw",
        "relation_name": f"`db`.`sch`.`{name}`",
    }


def _setup(tmp_path: Path, *, broken: bool = False) -> Path:
    _manifest(tmp_path / "prod.json", {"model.prod.orders": _model("orders")}, {})
    if not broken:
        _manifest(tmp_path / "cons.json", {}, {"source.cons.raw.orders": _source("orders")})
    config = tmp_path / "config.yml"
    config.write_text(
        "version: 1\nprojects:\n"
        "  - {name: prod, manifest: prod.json}\n"
        "  - {name: cons, manifest: cons.json}\n"
    )
    return config


def test_build_writes_all_outputs_and_exits_zero(tmp_path: Path) -> None:
    config, out = _setup(tmp_path), tmp_path / "out"
    err = io.StringIO()

    code = main(["build", "--config", str(config), "--out", str(out)], err)

    assert code == 0
    assert {p.name for p in out.iterdir()} == OUTPUTS
    assert "match" in (out / "graph.json").read_text()
    assert "2 nodes" in err.getvalue()


def test_failing_manifest_exits_one_and_is_summarized(tmp_path: Path) -> None:
    config, out = _setup(tmp_path, broken=True), tmp_path / "out"
    err = io.StringIO()

    code = main(["build", "--config", str(config), "--out", str(out)], err)

    assert code == 1
    assert {p.name for p in out.iterdir()} == OUTPUTS
    assert "manifest_error: cons" in err.getvalue()


def test_invalid_config_exits_two(tmp_path: Path) -> None:
    config = tmp_path / "config.yml"
    config.write_text("version: 99\nprojects: []\n")
    err = io.StringIO()

    code = main(["build", "--config", str(config), "--out", str(tmp_path / "out")], err)

    assert code == 2
    assert "invalid config" in err.getvalue()
    assert not (tmp_path / "out").exists()


def test_missing_config_exits_two(tmp_path: Path) -> None:
    err = io.StringIO()
    code = main(
        ["build", "--config", str(tmp_path / "absent.yml"), "--out", str(tmp_path / "o")], err
    )
    assert code == 2


def test_mixed_local_and_gcs_with_failing_gcs_project(tmp_path: Path) -> None:
    _manifest(tmp_path / "prod.json", {"model.prod.orders": _model("orders")}, {})
    config = tmp_path / "config.yml"
    config.write_text(
        "version: 1\nprojects:\n"
        "  - {name: prod, manifest: prod.json}\n"
        "  - {name: cons, manifest: 'gs://bkt/cons.json'}\n"
        "  - {name: other, manifest: 'gs://bkt/other.json'}\n"
    )
    cons = json.dumps(
        {"metadata": {}, "nodes": {}, "sources": {"source.cons.raw.orders": _source("orders")}}
    ).encode()
    blobs = {"cons.json": cons}

    class Blob:
        def __init__(self, name: str) -> None:
            self.name = name

        def download_as_bytes(self) -> bytes:
            if self.name not in blobs:
                raise ConnectionError("down")
            return blobs[self.name]

    class Bucket:
        def blob(self, name: str) -> Blob:
            return Blob(name)

    class Client:
        def bucket(self, name: str) -> Bucket:
            return Bucket()

    err = io.StringIO()
    code = main(
        ["build", "--config", str(config), "--out", str(tmp_path / "out")], err, lambda: Client()
    )

    assert code == 1
    assert "manifest_error: other" in err.getvalue()
    assert "manifest_error: cons" not in err.getvalue()
    assert "2 nodes, 1 edges" in err.getvalue()


def test_missing_arguments_is_a_usage_error() -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["build"], io.StringIO())
    assert exit_info.value.code == 2
