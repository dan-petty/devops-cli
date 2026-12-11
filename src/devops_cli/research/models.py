"""The typed list of components that a repository pins (#3896)."""

from __future__ import annotations

from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field


class ComponentKind(StrEnum):
    """The class of file or entry that holds a pin."""

    PYTHON_PACKAGE = "python-package"
    NODE_PACKAGE = "node-package"
    TOOL = "tool"
    CONTAINER_IMAGE = "container-image"
    DEVCONTAINER_FEATURE = "devcontainer-feature"
    ACTION = "action"
    CHART = "chart"
    TERRAFORM_PROVIDER = "terraform-provider"


class Ecosystem(StrEnum):
    """The registry or release channel that publishes a pinned component.

    `unknown` is a component whose publisher the reader cannot name from the pin alone. It stays
    in the list and in the count, so a later step can map it.
    """

    PYPI = "pypi"
    NPM = "npm"
    DOCKER = "docker"
    GITHUB_ACTIONS = "github-actions"
    GITHUB_RELEASE = "github-release"
    HELM = "helm"
    TERRAFORM = "terraform"
    DEVCONTAINER_FEATURE = "devcontainer-feature"
    UNKNOWN = "unknown"


class Component(BaseModel):
    """One pin: a named component at a version, in one place of one file.

    `file` is the path from the repository root, with `/` separators. `line` counts from 1, and is
    0 when the file's parser gives no line and the text of the file does not show it. `commit` is
    the commit sha that an Action pin names, beside its version, and empty for a pin that names
    none.

    `osv_ecosystem` and `osv_name` are the identity that OSV gives the component, which differs
    from its inventory identity for an image, a chart or a release binary; `purl` is the package
    URL of a package, `registry` the host of an image, and `repo` the upstream repository
    `owner/name`. Each is empty when the pin and its watch entry give none, so a component that
    no watch entry names keeps the ecosystem `unknown` and stays in the count.
    """

    model_config = ConfigDict(frozen=True)

    kind: ComponentKind
    ecosystem: Ecosystem
    name: str
    version: str
    file: str
    line: int
    commit: str = ""
    osv_ecosystem: str = ""
    osv_name: str = ""
    purl: str = ""
    registry: str = ""
    repo: str = ""


class InventorySummary(BaseModel):
    """How many components the inventory holds, in total and for each kind and ecosystem."""

    model_config = ConfigDict(frozen=True)

    total: int
    unknown: int
    by_kind: dict[str, int]
    by_ecosystem: dict[str, int]


class Inventory(BaseModel):
    """Every pin of a repository, ordered by file, then line, then name."""

    model_config = ConfigDict(frozen=True)

    components: list[Component]
    summary: InventorySummary


class AdvisoryFinding(BaseModel):
    """One advisory that affects the pinned version of one component (#3898, #3987).

    A finding is an advisory that affects the pin: OSV matched the version to the affected ranges
    (`source` is `OSV`), or the version of a GitHub Action, image, chart or release matched a range
    of a GitHub advisory (`source` is `GitHub`). `locations` lists each `file:line` that pins the
    component at this version; `component` is the first of them. `affected_range` and
    `fixed_version` are those of the record, as `>=0 <5.4` and `5.4`; a package with more than one
    fix lists them all. `exploited` is true when a CVE of the advisory is in the CISA KEV list.
    """

    model_config = ConfigDict(frozen=True)

    component: Component
    locations: list[str]
    advisory_id: str
    aliases: list[str]
    severity: str
    summary: str
    affected_range: str
    fixed_version: str
    source: str
    exploited: bool = False


class LookupFailure(BaseModel):
    """A lookup that got no answer. Its component has no verdict: it is not clean.

    `advisory_id` is empty when the query for the component failed, and names the advisory when
    its record could not be read.
    """

    model_config = ConfigDict(frozen=True)

    ecosystem: Ecosystem
    name: str
    version: str
    advisory_id: str
    reason: str


class AdvisorySummary(BaseModel):
    """What a run checked and what it left out.

    `queried` counts the distinct component versions that OSV or GitHub was asked about.
    `unpinned` counts the components of a checked kind that pin no exact release: a range, a
    branch, a commit or a tag such as `v7`. `exploited` counts the findings that the CISA KEV list
    flags. `not_covered` counts the components of each ecosystem that no source matches (an image,
    chart or release binary that the watch list does not map).
    """

    model_config = ConfigDict(frozen=True)

    components: int
    queried: int
    with_findings: int
    findings: int
    unpinned: int
    failed: int
    exploited: int
    not_covered: dict[str, int]


class AdvisoryReport(BaseModel):
    """The advisories of the pins of a repository, most severe first.

    `kev_failure` holds the reason that the CISA KEV list could not be read; it is empty
    otherwise. When it is set, no finding has a verdict for `exploited`.
    """

    model_config = ConfigDict(frozen=True)

    findings: list[AdvisoryFinding]
    failures: list[LookupFailure]
    kev_failure: str = ""
    summary: AdvisorySummary


class SweepResult(StrEnum):
    """What the sweep did with one finding."""

    FILED = "filed"
    PLANNED = "planned"
    FILED_BEFORE = "filed-before"
    NOT_ACTIONABLE = "not-actionable"
    SKIPPED = "skipped"


class SweepEntry(BaseModel):
    """One finding of a sweep and its result (#3899).

    `issue` is the issue that intake filed, or the issue that holds the marker of a finding filed
    before. `possible_duplicate` is the issue that intake flags as the original of the candidate.
    `reason` is why intake skipped the candidate.
    """

    model_config = ConfigDict(frozen=True)

    source_id: str
    advisory_id: str
    name: str
    version: str
    severity: str
    result: SweepResult
    issue: int | None = None
    possible_duplicate: int | None = None
    reason: str = ""


class JudgedSweepEntry(BaseModel):
    """One record evaluated by the research judge inside `run_sweep` (#6569)."""

    model_config = ConfigDict(frozen=True)

    record_id: str
    verdict: str
    reason: str
    issue: int | None = None
    dropped: bool = False
    deferred: bool = False


class SweepReport(BaseModel):
    """What a sweep did: one entry for each finding, most severe first, and the open findings by
    severity (#3899).

    `open_findings` holds each severity of the scale, with zero for a severity with no finding. A
    dry run makes no request, so it holds no entry: `requests` lists the requests that a real run
    makes.
    """

    model_config = ConfigDict(frozen=True)

    dry_run: bool = False
    entries: list[SweepEntry] = []
    judged: list[JudgedSweepEntry] = Field(default_factory=list)
    judge_dropped: int = 0
    judge_unread: int = 0
    judge_stop_setting: str = ""
    open_findings: dict[str, int] = {}
    failed: int = 0
    deferred: int = 0
    requests: list[str] = []


class RenovateReleaseRow(BaseModel):
    """One dependency row read from a Renovate JSON report (#3907)."""

    model_config = ConfigDict(frozen=True)

    name: str
    current_version: str
    new_version: str = ""
    release_notes_url: str = ""
    behind: bool = False
    source_file: str = ""


class EndOfLifeRow(BaseModel):
    """End-of-life status of one pinned component from `endoflife.date` (#3907)."""

    model_config = ConfigDict(frozen=True)

    ecosystem: Ecosystem | None = None
    name: str
    version: str
    product: str = ""
    eol_from: str = ""
    is_eol: bool = False
    status: str = ""
    reason: str = ""


class ReleaseReport(BaseModel):
    """Combined Renovate version status and `endoflife.date` EOL report (#3907)."""

    model_config = ConfigDict(frozen=True)

    dry_run: bool = False
    renovate: list[RenovateReleaseRow] = Field(default_factory=list)
    eol: list[EndOfLifeRow] = Field(default_factory=list)
    failures: list[LookupFailure] = Field(default_factory=list)
    requests_made: int = 0
    request_limit: int = 50
    limit_reached: bool = False
    requests: list[str] = Field(default_factory=list)
