import pytest

from dbt_lineage_hub.application.build_lineage import BuildLineage, BuildRequest, ProjectSource
from dbt_lineage_hub.application.export_lineage import ExportLineage
from dbt_lineage_hub.domain.edge import EdgeKind, MatchMethod
from dbt_lineage_hub.domain.ids import ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage
from dbt_lineage_hub.domain.matching import IssueKind
from dbt_lineage_hub.domain.node import ResourceType
from tests.builders import declared, model, source

from .fakes import InMemoryManifestReader, RecordingWriter, empty_result


def producer_project() -> ProjectLineage:
    return ProjectLineage(ProjectId("prod"), [model("prod", "orders")], [])


def consumer_project() -> ProjectLineage:
    src, report = source("cons", "orders"), model("cons", "report", schema="out")
    return ProjectLineage(ProjectId("cons"), [src, report], [declared(src, report)])


def request() -> BuildRequest:
    return BuildRequest(
        (
            ProjectSource(ProjectId("prod"), "prod.json"),
            ProjectSource(ProjectId("cons"), "cons.json"),
        )
    )


# T30
def test_build_links_two_projects() -> None:
    reader = InMemoryManifestReader(
        {"prod.json": producer_project(), "cons.json": consumer_project()}
    )

    result = BuildLineage(reader).execute(request())

    matches = [e for e in result.graph.edges if e.kind is EdgeKind.MATCH]
    assert [(e.upstream.unique_id, e.downstream.unique_id, e.method) for e in matches] == [
        ("model.prod.orders", "source.cons.raw.orders", MatchMethod.EXACT)
    ]
    assert len(result.graph.edges) == 2
    assert result.report.manifest_errors == ()


# T31
def test_failing_manifest_is_reported_and_others_are_processed() -> None:
    reader = InMemoryManifestReader({"cons.json": consumer_project()})

    result = BuildLineage(reader).execute(request())

    assert [(e.project, e.detail) for e in result.report.manifest_errors] == [
        (ProjectId("prod"), "prod.json: not found")
    ]
    assert {n.id.project for n in result.graph.nodes} == {ProjectId("cons")}


def test_orphan_source_stays_visible_when_its_producer_fails() -> None:
    reader = InMemoryManifestReader({"prod.json": "invalid JSON", "cons.json": consumer_project()})

    result = BuildLineage(reader).execute(request())

    assert [e.detail for e in result.report.manifest_errors] == ["invalid JSON"]
    assert [(i.kind, i.source.unique_id) for i in result.report.issues] == [
        (IssueKind.EXTERNAL, "source.cons.raw.orders")
    ]
    assert any(n.resource_type is ResourceType.SOURCE for n in result.graph.nodes)


def test_all_manifests_failing_yields_empty_graph() -> None:
    result = BuildLineage(InMemoryManifestReader({})).execute(request())

    assert result.graph.nodes == ()
    assert len(result.report.manifest_errors) == 2


# T32
def test_export_calls_every_writer() -> None:
    first, second = RecordingWriter(), RecordingWriter()
    result = empty_result()

    ExportLineage([first, second]).execute(result)

    assert first.calls == [(result.graph, result.report)]
    assert second.calls == [(result.graph, result.report)]


def test_export_propagates_writer_error() -> None:
    failing, after = RecordingWriter(OSError("disk full")), RecordingWriter()

    with pytest.raises(OSError, match="disk full"):
        ExportLineage([failing, after]).execute(empty_result())
