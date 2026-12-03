from collections.abc import Mapping
from pathlib import Path
from typing import Any

import pytest

from dbt_lineage_hub.adapters.gcs import GcsClientError, split_gcs_destination
from dbt_lineage_hub.adapters.gcs_output_writer import GcsOutputWriter
from dbt_lineage_hub.adapters.outputs import RENDERERS, LocalOutputWriter, Renderer
from dbt_lineage_hub.application.ports import OutputWriteError
from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph

from .gcs_fakes import FakeClient, FakeError
from .sample import sample

NAMES = ["edges.csv", "graph.json", "graph_view.html", "graph.graphml"]


def _renderer(name: str) -> Renderer:
    def render(graph: LineageGraph, report: MatchReport) -> str:
        return f"{name}:{len(graph.nodes)}"

    return render


def _failing(graph: LineageGraph, report: MatchReport) -> str:
    raise RuntimeError("render failed")


FAKE_RENDERERS: dict[str, Renderer] = {name: _renderer(name) for name in NAMES}


def write(
    destination: str,
    client: FakeClient,
    renderers: Mapping[str, Renderer] = FAKE_RENDERERS,
) -> None:
    graph, report = sample()
    GcsOutputWriter(destination, lambda: client, renderers).write(graph, report)


@pytest.mark.parametrize(
    ("uri", "expected"),
    [
        ("gs://bkt", ("bkt", "")),
        ("gs://bkt/", ("bkt", "")),
        ("gs://bkt/lineage", ("bkt", "lineage")),
        ("gs://bkt/lineage/", ("bkt", "lineage")),
        ("gs://bkt/a/b//", ("bkt", "a/b")),
        ("gs://", None),
        ("gs:///prefix", None),
    ],
)
def test_split_destination(uri: str, expected: tuple[str, str] | None) -> None:
    assert split_gcs_destination(uri) == expected


def test_uploads_every_file_sorted_under_the_prefix() -> None:
    client = FakeClient()
    write("gs://bkt/lineage/2026-12-03/", client)
    assert [(b, n) for b, n, _, _ in client.uploads] == [
        ("bkt", f"lineage/2026-12-03/{name}") for name in sorted(NAMES)
    ]


def test_uploads_at_the_bucket_root_without_prefix() -> None:
    client = FakeClient()
    write("gs://bkt", client)
    assert [n for _, n, _, _ in client.uploads] == sorted(NAMES)


def test_content_types_and_bytes() -> None:
    client = FakeClient()
    write("gs://bkt", client)
    by_name = {name: (data, ctype) for _, name, data, ctype in client.uploads}
    assert by_name["graph.json"] == (b"graph.json:" + _count(), "application/json")
    assert by_name["edges.csv"][1] == "text/csv"
    assert by_name["graph_view.html"][1] == "text/html"
    assert by_name["graph.graphml"][1] == "application/xml"


def _count() -> bytes:
    return str(len(sample()[0].nodes)).encode()


def test_rendering_failure_uploads_nothing() -> None:
    client = FakeClient()

    with pytest.raises(RuntimeError, match="render failed"):
        write("gs://bkt", client, {**FAKE_RENDERERS, "zzz.json": _failing})
    assert client.uploads == []


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (ConnectionError("down"), "ConnectionError: down"),
        (FakeError(403), "access denied"),
        (FakeError(404), "bucket not found"),
    ],
)
def test_upload_failure_is_an_output_error(failure: Exception, message: str) -> None:
    with pytest.raises(OutputWriteError, match=message):
        write("gs://bkt/p", FakeClient(failure))


def test_client_creation_failure_is_an_output_error() -> None:
    def factory() -> Any:
        raise GcsClientError("google-cloud-storage is not installed")

    graph, report = sample()
    writer = GcsOutputWriter("gs://bkt", factory, FAKE_RENDERERS)
    with pytest.raises(OutputWriteError, match="not installed"):
        writer.write(graph, report)


def test_invalid_destination_is_an_output_error() -> None:
    with pytest.raises(OutputWriteError, match="invalid GCS URI"):
        write("gs://", FakeClient())


def test_gcs_and_local_outputs_are_the_same_bytes(tmp_path: Path) -> None:
    graph, report = sample()
    LocalOutputWriter(tmp_path).write(graph, report)
    client = FakeClient()

    GcsOutputWriter("gs://bkt", lambda: client).write(graph, report)

    assert sorted(p.name for p in tmp_path.iterdir()) == sorted(RENDERERS)
    assert {name: data for _, name, data, _ in client.uploads} == {
        p.name: p.read_bytes() for p in tmp_path.iterdir()
    }


def test_local_writer_renders_everything_before_writing(tmp_path: Path) -> None:
    graph, report = sample()
    writer = LocalOutputWriter(tmp_path / "out", {**FAKE_RENDERERS, "zzz.json": _failing})

    with pytest.raises(RuntimeError, match="render failed"):
        writer.write(graph, report)
    assert not (tmp_path / "out").exists()
