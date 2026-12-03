from pathlib import Path

import dbt_lineage_hub

from .layers import find_violations

PACKAGE_ROOT = Path(dbt_lineage_hub.__file__).parent


def write_module(root: Path, relative_path: str, source: str) -> None:
    module = root / relative_path
    module.parent.mkdir(parents=True, exist_ok=True)
    module.write_text(source)


def test_project_respects_layer_dependencies() -> None:
    assert find_violations(PACKAGE_ROOT) == []


def test_domain_cannot_import_application(tmp_path: Path) -> None:
    write_module(tmp_path, "domain/graph.py", "from dbt_lineage_hub.application import ports\n")

    assert find_violations(tmp_path) == ["domain/graph.py imports dbt_lineage_hub.application"]


def test_domain_cannot_import_adapters_through_relative_import(tmp_path: Path) -> None:
    write_module(tmp_path, "domain/graph.py", "from ..adapters import dbt\n")

    assert find_violations(tmp_path) == ["domain/graph.py imports dbt_lineage_hub.adapters"]


def test_domain_cannot_import_third_party_library(tmp_path: Path) -> None:
    write_module(tmp_path, "domain/graph.py", "import yaml\n")

    assert find_violations(tmp_path) == ["domain/graph.py imports yaml"]


def test_domain_can_import_standard_library_and_itself(tmp_path: Path) -> None:
    write_module(
        tmp_path,
        "domain/graph.py",
        "from dataclasses import dataclass\nfrom .relation import RelationKey\n",
    )

    assert find_violations(tmp_path) == []


def test_application_cannot_import_adapters(tmp_path: Path) -> None:
    write_module(tmp_path, "application/build.py", "import dbt_lineage_hub.adapters.dbt\n")

    assert find_violations(tmp_path) == [
        "application/build.py imports dbt_lineage_hub.adapters.dbt"
    ]


def test_application_cannot_import_entrypoints(tmp_path: Path) -> None:
    write_module(tmp_path, "application/build.py", "from dbt_lineage_hub.entrypoints import cli\n")

    assert find_violations(tmp_path) == ["application/build.py imports dbt_lineage_hub.entrypoints"]


def test_application_can_import_domain(tmp_path: Path) -> None:
    write_module(tmp_path, "application/build.py", "from dbt_lineage_hub.domain import graph\n")

    assert find_violations(tmp_path) == []


def test_adapters_cannot_import_entrypoints(tmp_path: Path) -> None:
    write_module(tmp_path, "adapters/dbt.py", "from dbt_lineage_hub.entrypoints import cli\n")

    assert find_violations(tmp_path) == ["adapters/dbt.py imports dbt_lineage_hub.entrypoints"]
