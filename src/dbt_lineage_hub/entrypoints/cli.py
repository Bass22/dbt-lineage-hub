"""Command line entrypoint: `dbt-lineage-hub build --config <path> --out <dir>`."""

import argparse
import sys
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, TextIO

from dbt_lineage_hub.adapters.edges_csv import EdgesCsvWriter
from dbt_lineage_hub.adapters.gcs_manifest_reader import (
    GCS_SCHEME,
    GcsManifestReader,
    default_client_factory,
)
from dbt_lineage_hub.adapters.gcs_output_writer import GcsOutputWriter, split_gcs_destination
from dbt_lineage_hub.adapters.graph_json import GraphJsonWriter
from dbt_lineage_hub.adapters.graph_view_html import GraphViewHtmlWriter
from dbt_lineage_hub.adapters.graphml import GraphMlWriter
from dbt_lineage_hub.adapters.local_manifest_reader import LocalManifestReader
from dbt_lineage_hub.adapters.report_html import ReportHtmlWriter
from dbt_lineage_hub.adapters.report_json import ReportJsonWriter
from dbt_lineage_hub.adapters.routing_manifest_reader import RoutingManifestReader
from dbt_lineage_hub.adapters.yaml_config import ConfigError, LineageConfig, load_config
from dbt_lineage_hub.application.build_lineage import BuildLineage, BuildRequest, ProjectSource
from dbt_lineage_hub.application.export_lineage import ExportLineage
from dbt_lineage_hub.application.ports import LineageResult, LineageWriter, OutputWriteError
from dbt_lineage_hub.domain.ids import NodeId, ProjectId
from dbt_lineage_hub.domain.matching import Override

EXIT_OK = 0
EXIT_MANIFEST_FAILED = 1
EXIT_INVALID_CONFIG = 2
EXIT_OUTPUT_FAILED = 3


def main(
    argv: Sequence[str] | None = None,
    stderr: TextIO | None = None,
    gcs_client_factory: Callable[[], Any] = default_client_factory,
) -> int:
    err = stderr if stderr is not None else sys.stderr
    args = _parser().parse_args(argv)

    try:
        config = load_config(args.config)
    except ConfigError as error:
        print(f"error: invalid config: {error}", file=err)
        return EXIT_INVALID_CONFIG

    out: str = args.out
    if out.startswith(GCS_SCHEME) and split_gcs_destination(out) is None:
        print(f"error: invalid --out {out!r} (expected gs://bucket[/prefix])", file=err)
        return EXIT_INVALID_CONFIG

    reader = RoutingManifestReader(
        LocalManifestReader(args.config.resolve().parent),
        lambda: GcsManifestReader(gcs_client_factory),
    )
    result = BuildLineage(reader).execute(_request(config))
    export = ExportLineage(
        [GcsOutputWriter(out, _local_writers, gcs_client_factory)]
        if out.startswith(GCS_SCHEME)
        else _local_writers(Path(out))
    )
    try:
        export.execute(result)
    except OutputWriteError as error:
        _print_summary(result, err)
        print(f"error: cannot write outputs: {error}", file=err)
        return EXIT_OUTPUT_FAILED

    _print_summary(result, err)
    return EXIT_MANIFEST_FAILED if result.report.manifest_errors else EXIT_OK


def _local_writers(out: Path) -> list[LineageWriter]:
    return [
        GraphJsonWriter(out / "graph.json"),
        ReportJsonWriter(out / "report.json"),
        EdgesCsvWriter(out / "edges.csv"),
        GraphMlWriter(out / "graph.graphml"),
        ReportHtmlWriter(out / "report.html"),
        GraphViewHtmlWriter(out / "graph_view.html"),
    ]


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="dbt-lineage-hub")
    commands = parser.add_subparsers(dest="command", required=True)
    build = commands.add_parser("build", help="Build the cross-project lineage")
    build.add_argument("--config", type=Path, required=True, help="Path to the YAML config")
    build.add_argument(
        "--out", required=True, help="Output directory, or gs://bucket[/prefix] on GCS"
    )
    return parser


def _request(config: LineageConfig) -> BuildRequest:
    return BuildRequest(
        projects=tuple(ProjectSource(ProjectId(p.name), p.manifest) for p in config.projects),
        overrides=tuple(
            Override(
                NodeId(ProjectId(o.consumer_project), o.source_unique_id),
                NodeId(ProjectId(o.producer_project), o.producer_unique_id),
                o.reason,
            )
            for o in config.overrides
        ),
        allow_candidate_edge=config.matching.allow_unique_database_table_candidate,
    )


def _print_summary(result: LineageResult, err: TextIO) -> None:
    report = result.report
    print(
        f"{len(result.graph.nodes)} nodes, {len(result.graph.edges)} edges, "
        f"{len(report.issues)} match issues, {len(report.manifest_errors)} manifest errors, "
        f"{len(report.project_cycles)} project cycles, {len(report.node_cycles)} node cycles",
        file=err,
    )
    for kind, count in sorted(Counter(str(issue.kind) for issue in report.issues).items()):
        print(f"  {kind}: {count}", file=err)
    for failure in report.manifest_errors:
        print(f"  manifest_error: {failure.project}: {failure.detail}", file=err)


if __name__ == "__main__":
    raise SystemExit(main())
