"""The sections of the report: one ordered table shared by report.json and report.html."""

from dataclasses import dataclass

from dbt_lineage_hub.domain.matching import IssueKind


@dataclass(frozen=True, slots=True)
class ReportSection:
    key: str
    title: str
    help: str
    # What a non-empty section calls for: a fix ("err") or a review ("warn"); None is informational.
    severity: str | None = None
    issue_kind: IssueKind | None = None


# Display order, also the order of the navigation: to fix, to review, then information.
SECTIONS = (
    ReportSection(
        "summary",
        "Summary",
        "Totals of this build: projects, nodes, links and issues per category.",
    ),
    ReportSection(
        "manifest_errors",
        "Manifest errors",
        "Manifests that could not be read; other projects are still processed.",
        severity="err",
    ),
    ReportSection(
        "invalid_overrides",
        "Invalid overrides",
        "Overrides pointing to an unknown source, project or producer; ignored.",
        severity="err",
        issue_kind=IssueKind.INVALID_OVERRIDE,
    ),
    ReportSection(
        "collisions",
        "Collisions",
        "Sources matching several producers; no link until an override picks one.",
        severity="warn",
        issue_kind=IssueKind.AMBIGUOUS,
    ),
    ReportSection(
        "candidates",
        "Candidates",
        "Unique match on database and table name only (e.g. different schema); not exact.",
        severity="warn",
        issue_kind=IssueKind.CANDIDATE,
    ),
    ReportSection(
        "project_cycles",
        "Project cycles",
        "Projects depending on each other through confirmed cross-project links.",
        severity="warn",
    ),
    ReportSection(
        "node_cycles",
        "Node cycles",
        "Groups of nodes depending on each other (declared and confirmed links).",
        severity="warn",
    ),
    ReportSection(
        "unresolved_sources",
        "Unresolved sources",
        "Sources with no producer in any project: external or missing project.",
        issue_kind=IssueKind.EXTERNAL,
    ),
    ReportSection(
        "same_project",
        "Same-project sources",
        "Sources reading their own project's relation; not linked, to avoid cycles.",
        issue_kind=IssueKind.SAME_PROJECT,
    ),
    ReportSection(
        "match_edges",
        "Match edges",
        "Cross-project links between a producer and a source, and how each was made.",
    ),
    ReportSection(
        "project_view",
        "Project view",
        "Per project: direct and indirect (dashed) producers and consumers, and pending links.",
    ),
)

BY_KEY = {section.key: section for section in SECTIONS}
ISSUE_SECTIONS = tuple(section for section in SECTIONS if section.issue_kind is not None)
