from importlib import metadata

import dbt_lineage_hub


def test_package_exposes_its_installed_version() -> None:
    assert dbt_lineage_hub.__version__ == metadata.version("dbt-lineage-hub")
