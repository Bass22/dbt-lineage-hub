from collections.abc import Callable
from pathlib import Path
from typing import Any

import pytest

from dbt_lineage_hub.adapters.gcs_output_writer import GcsOutputWriter, split_gcs_destination
from dbt_lineage_hub.adapters.graph_json import GraphJsonWriter
from dbt_lineage_hub.application.ports import LineageWriter, ManifestReadError, OutputWriteError
from dbt_lineage_hub.domain.global_lineage import MatchReport
from dbt_lineage_hub.domain.graph import LineageGraph

from .sample import sample

NAMES = ["edges.csv", "graph.json", "graph_view.html", "graph.graphml"]


class FileWriter:
    def __init__(self, path: Path) -> None:
        self._path = path

    def write(self, graph: LineageGraph, report: MatchReport) -> None:
        self._path.write_bytes(f"{self._path.name}:{len(graph.nodes)}".encode())


class FailingWriter:
    def write(self, graph: LineageGraph, report: MatchReport) -> None:
        raise RuntimeError("render failed")


def local_writers(out: Path) -> list[LineageWriter]:
    return [FileWriter(out / name) for name in NAMES]


class FakeBlob:
    def __init__(self, client: "FakeClient", bucket: str, name: str) -> None:
        self._client, self._bucket, self._name = client, bucket, name

    def upload_from_string(self, data: bytes, content_type: str) -> None:
        if self._client.failure is not None:
            raise self._client.failure
        self._client.uploads.append((self._bucket, self._name, data, content_type))


class FakeClient:
    def __init__(self, failure: Exception | None = None) -> None:
        self.failure = failure
        self.uploads: list[tuple[str, str, bytes, str]] = []

    def bucket(self, name: str) -> Any:
        client = self

        class Bucket:
            def blob(self, obj: str) -> FakeBlob:
                return FakeBlob(client, name, obj)

        return Bucket()


def write(
    destination: str,
    client: FakeClient,
    writers: Callable[[Path], list[LineageWriter]] = local_writers,
) -> None:
    graph, report = sample()
    GcsOutputWriter(destination, writers, lambda: client).write(graph, report)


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

    def writers(out: Path) -> list[LineageWriter]:
        return [*local_writers(out), FailingWriter()]

    with pytest.raises(RuntimeError, match="render failed"):
        write("gs://bkt", client, writers)
    assert client.uploads == []


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (ConnectionError("down"), "ConnectionError: down"),
        (type("Forbidden", (Exception,), {"code": 403})("no"), "access denied"),
    ],
)
def test_upload_failure_is_an_output_error(failure: Exception, message: str) -> None:
    with pytest.raises(OutputWriteError, match=message):
        write("gs://bkt/p", FakeClient(failure))


def test_client_creation_failure_is_an_output_error() -> None:
    def factory() -> Any:
        raise ManifestReadError("google-cloud-storage is not installed")

    graph, report = sample()
    writer = GcsOutputWriter("gs://bkt", local_writers, factory)
    with pytest.raises(OutputWriteError, match="not installed"):
        writer.write(graph, report)


def test_invalid_destination_is_an_output_error() -> None:
    with pytest.raises(OutputWriteError, match="invalid GCS URI"):
        write("gs://", FakeClient())


def test_output_matches_the_local_writers(tmp_path: Path) -> None:
    graph, report = sample()
    GraphJsonWriter(tmp_path / "graph.json").write(graph, report)
    client = FakeClient()

    def writers(out: Path) -> list[LineageWriter]:
        return [GraphJsonWriter(out / "graph.json")]

    GcsOutputWriter("gs://bkt", writers, lambda: client).write(graph, report)
    assert [u[2] for u in client.uploads] == [(tmp_path / "graph.json").read_bytes()]
