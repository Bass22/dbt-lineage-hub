"""Parsing step shared by the manifest readers."""

from dbt_lineage_hub.application.ports import ManifestReadError
from dbt_lineage_hub.domain.ids import ProjectId
from dbt_lineage_hub.domain.lineage import ProjectLineage

from .dbt_manifest import ManifestError, parse_manifest


def parse_located_manifest(project: ProjectId, location: str, content: bytes) -> ProjectLineage:
    try:
        return parse_manifest(project, content).lineage
    except ManifestError as error:
        raise ManifestReadError(f"{location}: {error}") from error
