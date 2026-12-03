import json
from typing import Any

import pytest

from dbt_lineage_hub.adapters.gcs_manifest_reader import GcsManifestReader
from dbt_lineage_hub.adapters.routing_manifest_reader import RoutingManifestReader
from dbt_lineage_hub.application.ports import ManifestReadError
from dbt_lineage_hub.domain.ids import NodeId, ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage

PROJECT = ProjectId("p")
MANIFEST = json.dumps(
    {
        "metadata": {},
        "nodes": {
            "model.p.m": {
                "resource_type": "model",
                "name": "m",
                "relation_name": "`db`.`s`.`m`",
                "config": {"materialized": "table"},
            }
        },
        "sources": {},
    }
).encode()


class FakeError(Exception):
    def __init__(self, code: int | None) -> None:
        super().__init__("boom")
        self.code = code


class FakeBlob:
    def __init__(self, outcome: bytes | Exception) -> None:
        self._outcome = outcome

    def download_as_bytes(self) -> bytes:
        if isinstance(self._outcome, Exception):
            raise self._outcome
        return self._outcome


class FakeClient:
    def __init__(self, outcome: bytes | Exception = MANIFEST) -> None:
        self.outcome = outcome
        self.requests: list[tuple[str, str]] = []

    def bucket(self, name: str) -> Any:
        client = self

        class Bucket:
            def blob(self, obj: str) -> FakeBlob:
                client.requests.append((name, obj))
                return FakeBlob(client.outcome)

        return Bucket()


def test_reads_and_parses_manifest() -> None:
    client = FakeClient()
    lineage = GcsManifestReader(lambda: client).read(PROJECT, "gs://bkt/dbt/p/manifest.json")
    assert client.requests == [("bkt", "dbt/p/manifest.json")]
    assert [n.id for n in lineage.nodes] == [NodeId(PROJECT, "model.p.m")]


def test_client_created_once() -> None:
    created: list[FakeClient] = []

    def factory() -> FakeClient:
        created.append(FakeClient())
        return created[-1]

    reader = GcsManifestReader(factory)
    reader.read(PROJECT, "gs://b/a.json")
    reader.read(PROJECT, "gs://b/b.json")
    assert len(created) == 1


@pytest.mark.parametrize(
    ("outcome", "message"),
    [
        (FakeError(404), "not found"),
        (FakeError(403), "access denied"),
        (ConnectionError("down"), "ConnectionError: down"),
        (b"not json", "gs://b/o.json"),
    ],
)
def test_read_errors(outcome: bytes | Exception, message: str) -> None:
    reader = GcsManifestReader(lambda: FakeClient(outcome))
    with pytest.raises(ManifestReadError, match=message):
        reader.read(PROJECT, "gs://b/o.json")


def test_client_creation_failure_is_a_read_error() -> None:
    def factory() -> Any:
        raise ManifestReadError("google-cloud-storage is not installed")

    with pytest.raises(ManifestReadError, match="not installed"):
        GcsManifestReader(factory).read(PROJECT, "gs://b/o.json")


def test_invalid_uri() -> None:
    with pytest.raises(ManifestReadError, match="invalid GCS URI"):
        GcsManifestReader(FakeClient).read(PROJECT, "gs://bucket")


class Recorder:
    def __init__(self, name: str) -> None:
        self.name = name
        self.locations: list[str] = []

    def read(self, project: ProjectId, location: str) -> ProjectLineage:
        self.locations.append(location)
        return ProjectLineage(project, (), ())


def test_routing_by_scheme_and_lazy_gcs() -> None:
    local, gcs = Recorder("local"), Recorder("gcs")
    built: list[Recorder] = []

    def gcs_factory() -> Recorder:
        built.append(gcs)
        return gcs

    reader = RoutingManifestReader(local, gcs_factory)
    reader.read(PROJECT, "a/manifest.json")
    assert built == []
    reader.read(PROJECT, "gs://b/o.json")
    reader.read(PROJECT, "gs://b/p.json")
    assert local.locations == ["a/manifest.json"]
    assert gcs.locations == ["gs://b/o.json", "gs://b/p.json"]
    assert len(built) == 1
