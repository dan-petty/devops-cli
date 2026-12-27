"""The alternatives check reads the facts of the project: the tools in use and the ADRs (#4661).

A `covers` or `partly` verdict whose tool the repository already uses becomes `in-use` by a code
rule. The inventory of the repository holds the package URLs of the SBOM that the dependency graph
exports, the text of the deployed paths of a clone, and the packages that deps.dev links to the
GitHub project of the tool. `rejected` needs an option of the ADR that rejects the tool. A check
records the canonical id of its tool and the hash of the ADRs it read, and an item whose hash
differs from the ADRs at HEAD is checked again.

The roadmap is the in-memory store, deps.dev and PyPI answer at the HTTP edge through `web`, and a
clone is a tree under `tmp_path`. The census replay reads `tests/fixtures/roadmap/
alternatives_census.json`: the 97 `covers` and `partly` checks of the census of 2026-11-11, and the
SBOM, the deployed reference lines, the PyPI projects and the deps.dev answers recorded at the commit it names.
"""

from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlsplit

import pytest

from devops_cli.config.defaults import DEFAULT_DEPS_DEV_PROJECT_URL
from devops_cli.roadmap import alternatives
from devops_cli.roadmap.adr import Adr, adr_of
from devops_cli.roadmap.alternatives import (
    AlternativesPlan,
    AlternativesReply,
    AlternativesTools,
    Check,
    ToolFacts,
    Verdict,
    select_items,
)
from devops_cli.roadmap.inventory import (
    Inventory,
    _install_packages,
    _tool_entries,
    canonical_id,
    project_of,
    read_inventory,
)
from devops_cli.roadmap.stores.store import AlternativesRecordKey, ItemField
from tests.support.fakes.http import WebFake
from tests.support.fakes.roadmap_store import InMemoryRoadmapStore
from tests.support.paths import FIXTURES, REPO_ROOT
from tests.support.roadmap_alternatives import (
    apply_alternatives,
    record_deps_dev_package,
    with_check_block,
)

pytestmark = pytest.mark.usefixtures("keyring_store")

REPO = "example/roadmap"
NOW = datetime(2026, 11, 12, 12, 0, tzinfo=UTC)
PATHS = ("k8s", "tf", ".devcontainer")
REASON = "The tool reads a directory, and the item needs that."
IN_REPOSITORY = "The repository already uses this tool."
CENSUS = FIXTURES / "roadmap" / "alternatives_census.json"
_CENSUS_FLOOR = 40


@pytest.fixture
def store() -> InMemoryRoadmapStore:
    return InMemoryRoadmapStore(repo=REPO, is_private=False)


def _item(store: InMemoryRoadmapStore, title: str = "Scan a directory") -> int:
    return store.seed_issue(
        title,
        body="The job needs to read every file of a directory.",
        fields={ItemField.PRIORITY: "P2-Medium", ItemField.STATUS: "New"},
        author_association="COLLABORATOR",
    )


def _facts(url: str, *, project: str | None = None) -> ToolFacts:
    name = urlsplit(url).path.strip("/").removeprefix("project/")
    return ToolFacts(
        name=name,
        url=url,
        license="MIT",
        last_activity=NOW - timedelta(days=3),
        project=project,
    )


def _check(
    store: InMemoryRoadmapStore,
    number: int,
    facts: ToolFacts,
    *,
    inventory: Inventory | None = None,
    adrs: tuple[Adr, ...] = (),
    **changes: Any,
) -> Check:
    """The check of item `number` from a reply that gives `covers` for the tool of `facts`."""
    item = store.item(number)
    assert item is not None
    tools = AlternativesTools(store=store)
    tools.searches.append(alternatives.Search("scanner", 1))
    tools.facts[facts.url] = facts
    reply = AlternativesReply(reason=REASON, verdict=Verdict.COVERS, tool_url=facts.url)
    reply = reply.model_copy(update=changes)
    check = alternatives.validate_reply(item, reply, tools, NOW, adrs, inventory=inventory)
    assert isinstance(check, Check)
    return check


def _deps_dev(web: WebFake, project: str, *packages: tuple[str, str]) -> None:
    """Make deps.dev link each `(system, name)` of `packages` to `project` as its source."""
    body = {
        "versions": [
            {
                "versionKey": {"system": system, "name": name, "version": "1.0.0"},
                "relationType": "SOURCE_REPO",
                "relationProvenance": "UNVERIFIED_METADATA",
            }
            for system, name in packages
        ]
    }
    url = DEFAULT_DEPS_DEV_PROJECT_URL.format(project=quote(project, safe=""))
    web.content(url, json.dumps(body).encode())


# ── The tools in use ──────────────────────────────────────────────────────────


@pytest.mark.parametrize(
    ("url", "purl"),
    [
        pytest.param("https://pypi.org/project/MCP", "pkg:pypi/mcp@2.3.0", id="pypi"),
        pytest.param(
            "https://github.com/actions/checkout",
            "pkg:githubactions/actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
            id="action",
        ),
        pytest.param(
            "https://github.com/github/codeql-action",
            "pkg:githubactions/github/codeql-action/init@2892aa5e19bbd11bc0cff5427e3b750a04d9e3c2",
            id="action-with-a-path",
        ),
        pytest.param(
            "https://github.com/devcontainers/cli",
            "pkg:npm/%40devcontainers/cli@0.89.0",
            id="npm-scope",
        ),
    ],
)
def test_a_tool_whose_package_the_sbom_holds_is_in_use(
    store: InMemoryRoadmapStore, url: str, purl: str
) -> None:
    store.seed_dependencies("pkg:pypi/httpx@0.28.1", purl)
    number = _item(store)

    check = _check(store, number, _facts(url), inventory=read_inventory(store, None, PATHS))

    assert (
        check.verdict,
        IN_REPOSITORY in check.comment.splitlines(),
        IN_REPOSITORY in check.new_body.splitlines(),
    ) == (Verdict.IN_USE, False, True)


def test_a_tool_that_the_deployed_paths_of_the_clone_name_is_in_use(
    store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """A service or a CLI that no manifest names: the deployed paths name its full `owner/name` in
    any case. A word in another path, or a longer word, names no tool."""
    (tmp_path / "k8s" / "gateway").mkdir(parents=True)
    (tmp_path / "k8s" / "gateway" / "deployment.yaml").write_text(
        "image: ghcr.io/berriai/LiteLLM:main\n", encoding="utf-8"
    )
    (tmp_path / "docs").mkdir()
    (tmp_path / "docs" / "notes.md").write_text("Velero backs up volumes.\n", encoding="utf-8")
    (tmp_path / "tf").mkdir()
    (tmp_path / "tf" / "main.tf").write_text('source = "trivyscan"\n', encoding="utf-8")
    inventory = read_inventory(store, tmp_path, PATHS)
    number = _item(store)

    verdicts = [
        _check(store, number, _facts(url), inventory=inventory).verdict
        for url in (
            "https://github.com/BerriAI/litellm",
            "https://github.com/velero-io/velero",
            "https://github.com/aquasecurity/trivy",
        )
    ]

    assert verdicts == [Verdict.IN_USE, Verdict.COVERS, Verdict.COVERS]


_MANIFEST_KEYS = "resources:\n  limits:\n    cpu: 10m\n  requests:\n    cpu: 10m\n"


@pytest.mark.parametrize(
    ("url", "project", "text"),
    [
        pytest.param(
            "https://pypi.org/project/limits",
            "github.com/alisaifee/limits",
            _MANIFEST_KEYS,
            id="limits-key",
        ),
        pytest.param(
            "https://pypi.org/project/requests",
            "github.com/psf/requests",
            _MANIFEST_KEYS,
            id="requests-key",
        ),
        pytest.param(
            "https://github.com/semantic-release/github",
            "github.com/semantic-release/github",
            "github: enabled\n",
            id="common-word",
        ),
    ],
)
def test_a_manifest_key_or_a_common_word_names_no_tool(url: str, project: str, text: str) -> None:
    """`Inventory.uses` reads a structured reference only (#6442): the Kubernetes keys
    `resources.limits` and `resources.requests` and the word `github` name no tool."""
    assert Inventory(frozenset(), text).uses(url, project) is False


@pytest.mark.parametrize(
    ("url", "project", "text"),
    [
        pytest.param(
            "https://pypi.org/project/litellm",
            "github.com/BerriAI/litellm",
            "image: ghcr.io/berriai/LiteLLM:main\n",
            id="image",
        ),
        pytest.param(
            "https://pypi.org/project/litellm",
            "github.com/BerriAI/litellm",
            "chart: oci://ghcr.io/berriai/litellm\n",
            id="chart",
        ),
        pytest.param(
            "https://github.com/semantic-release/github",
            "github.com/semantic-release/github",
            "uses: semantic-release/github@v6\n",
            id="workflow-reference",
        ),
        pytest.param(
            "https://github.com/jqlang/jq",
            "github.com/jqlang/jq",
            "RUN apt-get install -y --no-install-recommends jq\n",
            id="install-line",
        ),
    ],
)
def test_a_structured_reference_of_the_deployed_text_names_the_tool(
    url: str, project: str, text: str
) -> None:
    """An image, a chart, a workflow `uses:` line and a package install line name the tool of the
    reference (#6442)."""
    assert Inventory(frozenset(), text).uses(url, project) is True


def test_an_exact_tool_list_entry_names_the_tool() -> None:
    """The tool list of the deployed source modules holds the program names (#6442)."""
    inventory = Inventory(tools=frozenset({"trivy"}))

    assert inventory.uses("https://github.com/aquasecurity/trivy", None) is True


def test_the_tool_list_of_the_deployed_source_modules_holds_its_programs(
    store: InMemoryRoadmapStore, tmp_path: Path
) -> None:
    """`read_inventory` parses the deployed source modules with `ast`: the string of an assignment
    to an upper-case name and the first string argument of a call are entries, and a dict key and
    a docstring are none (#6442)."""
    commands = tmp_path / "src" / "devops_cli" / "config" / "commands.py"
    commands.parent.mkdir(parents=True)
    commands.write_text(
        '"""The commands, such as `vale`."""\n\nBIN_OPA: str = "opa"\n',
        encoding="utf-8",
    )
    runner = tmp_path / "src" / "devops_cli" / "roadmap" / "runner_tools.py"
    runner.parent.mkdir(parents=True)
    runner.write_text(
        'RUNNER_TOOLS = (_devtools("jq", "test:live"),)\n\nNOT_IN_RUNNER = {"vale": "reason"}\n',
        encoding="utf-8",
    )
    inventory = read_inventory(
        store,
        tmp_path,
        ("src/devops_cli/config/commands.py", "src/devops_cli/roadmap/runner_tools.py"),
    )

    assert inventory.tools == frozenset({"opa", "jq"})


def test_the_tool_list_keeps_program_constants_and_call_arguments() -> None:
    """Only call arguments and `BIN_*` / `*_COMMAND` upper-case constants enter `_tool_entries` (#8427)."""
    source = (
        '_COLLECTION_KEY = "collection"\n'
        'BIN_OPA = "opa"\n'
        'RUNNER_COMMAND = "ansible-runner"\n'
        "[BIN_OPA, RUNNER_COMMAND]\n"
        'check_binary("git")\n'
    )

    assert _tool_entries(source) == frozenset({"opa", "ansible-runner", "git"})


def test_install_packages_joins_continued_lines() -> None:
    """Backslash-continued install lines join before matching packages (#8427)."""
    text = "RUN pip install requests>=2.0 \\\n    flask==3.0\n"

    assert _install_packages(text) == frozenset({"requests", "flask"})


@pytest.mark.parametrize(
    ("line", "expected"),
    [
        ("pip install requests>=2.0", "requests"),
        ("pip install urllib3<3", "urllib3"),
        ("pip install ruff!=0.1.0", "ruff"),
        ("pip install pydantic~=2.0", "pydantic"),
        ("pip install flask==3.0", "flask"),
    ],
)
def test_install_packages_cuts_version_specifiers(line: str, expected: str) -> None:
    """Install tokens cut at `<`, `>`, `=`, `!`, or `~` before storing the package name (#8427)."""
    assert _install_packages(line) == frozenset({expected})


@pytest.mark.parametrize(
    ("url", "project", "text"),
    [
        pytest.param(
            "https://pypi.org/project/limits",
            "github.com/alisaifee/limits",
            _MANIFEST_KEYS,
            id="limits",
        ),
        pytest.param(
            "https://github.com/semantic-release/github",
            "github.com/semantic-release/github",
            "github: enabled\n",
            id="semantic-release-github",
        ),
    ],
)
def test_a_partly_reply_whose_tool_no_structured_reference_names_stays_partly(
    store: InMemoryRoadmapStore, url: str, project: str, text: str
) -> None:
    """The check keeps the verdict of a `partly` reply when the inventory finds no use of the
    tool (#6442)."""
    number = _item(store)

    check = _check(
        store,
        number,
        _facts(url, project=project),
        inventory=Inventory(frozenset(), text),
        verdict=Verdict.PARTLY,
    )

    assert (check.verdict, check.in_repository) == (Verdict.PARTLY, False)


def test_a_github_tool_whose_package_deps_dev_links_and_the_sbom_holds_is_in_use(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    """The repository `modelcontextprotocol/python-sdk` ships the PyPI package `mcp`."""
    project = "github.com/modelcontextprotocol/python-sdk"
    _deps_dev(web, project, ("PYPI", "MCP"), ("GO", "github.com/modelcontextprotocol/python-sdk"))
    store.seed_dependencies("pkg:pypi/mcp@2.3.0")
    number = _item(store)

    check = _check(
        store,
        number,
        _facts("https://github.com/modelcontextprotocol/python-sdk"),
        inventory=read_inventory(store, None, PATHS),
    )

    assert (check.verdict, web.requested) == (
        Verdict.IN_USE,
        [DEFAULT_DEPS_DEV_PROJECT_URL.format(project=quote(project, safe=""))],
    )


@pytest.mark.usefixtures("shared_valkey")
def test_a_second_deps_dev_read_of_one_project_sends_no_request(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    """deps.dev fact reuse (#4668): two inventory reads link the packages of one project, with
    the memory tier of the process empty between them, as in a new process."""
    from devops_cli.valkey.tiered import reset_tiered_mappings

    project = "github.com/example/tool"
    _deps_dev(web, project, ("PYPI", "example-tool"))
    store.seed_dependencies("pkg:pypi/example-tool@1.0.0")

    first = read_inventory(store, None, PATHS).uses(f"https://{project}", project)
    reset_tiered_mappings()
    second = read_inventory(store, None, PATHS).uses(f"https://{project}", project)

    assert (first, second, web.requested) == (
        True,
        True,
        [DEFAULT_DEPS_DEV_PROJECT_URL.format(project=quote(project, safe=""))],
    )


def test_a_tool_that_no_source_holds_keeps_its_verdict_and_an_empty_sbom_asks_no_deps_dev(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    """deps.dev answers 404 for a project it does not know. With no package in the SBOM, no
    package that deps.dev links can be in it, so the check asks deps.dev nothing."""
    number = _item(store)
    url = "https://github.com/velero-io/velero"
    empty = _check(store, number, _facts(url), inventory=read_inventory(store, None, PATHS))
    store.seed_dependencies("pkg:pypi/httpx@0.28.1")

    unknown = _check(store, number, _facts(url), inventory=read_inventory(store, None, PATHS))

    assert ((empty.verdict, unknown.verdict), len(web.requested)) == (
        (Verdict.COVERS, Verdict.COVERS),
        1,
    )


def test_a_package_read_gives_the_project_that_its_version_record_names_as_its_source(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    """The canonical id of a package tool is the GitHub project of its version record, so the
    package and the repository of one tool get one id."""
    record_deps_dev_package(
        web, "PYPI", "pydantic-ai-slim", source="github.com/Pydantic/Pydantic-AI"
    )
    tools = AlternativesTools(store=store)

    tools.deps_dev_package("PYPI", "pydantic-ai-slim")

    (facts,) = tools.facts.values()
    assert facts.project == "github.com/pydantic/pydantic-ai"


def test_a_version_record_with_a_link_that_is_no_url_still_gives_its_source(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    """A version record names a `SOURCE_REPO` link that the URL parser refuses, before its home
    page. The read does not raise: that string names no project, and the home page gives the
    project (#4676)."""
    from devops_cli.config.defaults import (
        DEFAULT_DEPS_DEV_PACKAGE_URL,
        DEFAULT_DEPS_DEV_VERSION_URL,
    )

    key = {"system": "PYPI", "name": "widget-kit"}
    web.content(
        DEFAULT_DEPS_DEV_PACKAGE_URL.format(system="PYPI", name="widget-kit"),
        json.dumps(
            {"versions": [{"versionKey": {**key, "version": "1.0.0"}, "isDefault": True}]}
        ).encode(),
    )
    version = {
        "versionKey": {**key, "version": "1.0.0"},
        "publishedAt": "2026-11-01T10:00:00Z",
        "licenses": ["MIT"],
        "links": [
            {"label": "SOURCE_REPO", "url": "https://[widget-host]/widget-kit"},
            {"label": "HOMEPAGE", "url": "https://github.com/Acme/Widget-Kit"},
        ],
    }
    web.content(
        DEFAULT_DEPS_DEV_VERSION_URL.format(system="PYPI", name="widget-kit", version="1.0.0"),
        json.dumps(version).encode(),
    )
    tools = AlternativesTools(store=store)

    tools.deps_dev_package("PYPI", "widget-kit")

    (facts,) = tools.facts.values()
    assert facts.project == "github.com/acme/widget-kit"


@pytest.mark.parametrize(
    ("url", "project", "expected"),
    [
        pytest.param(
            "https://github.com/Fission-AI/OpenSpec",
            None,
            "github.com/fission-ai/openspec",
            id="repository",
        ),
        pytest.param(
            "https://pypi.org/project/gidgethub",
            "github.com/gidgethub/gidgethub",
            "github.com/gidgethub/gidgethub",
            id="package-with-a-source",
        ),
        pytest.param(
            "https://pypi.org/project/Markdown_It.py", None, "pkg:pypi/markdown-it-py", id="package"
        ),
        pytest.param(
            "https://deps.dev/pypi/Markdown_It.py",
            None,
            "pkg:pypi/markdown-it-py",
            id="deps-dev-package-page",
        ),
        pytest.param(
            "https://deps.dev/cargo/serde", None, "https://deps.dev/cargo/serde", id="other-system"
        ),
        pytest.param("https://example.com/tool", None, "https://example.com/tool", id="other"),
    ],
)
def test_the_canonical_id_of_a_tool_is_its_github_project_else_its_package_url(
    url: str, project: str | None, expected: str
) -> None:
    assert canonical_id(url, project) == expected


@pytest.mark.parametrize(
    "text",
    [
        pytest.param("https://[cluster-ip]:6443/healthz", id="a-name-in-brackets"),
        pytest.param("http://[{host}]:{port}", id="a-template"),
        pytest.param("https://[::1", id="an-open-bracket"),
        pytest.param("https://example.com\uff1a8080", id="a-full-width-colon"),
    ],
)
def test_a_string_that_is_no_url_names_no_project_and_is_its_own_canonical_id(text: str) -> None:
    """A job record or a PyPI record can hold a string that the URL parser refuses. Such a
    string names no GitHub project and no PyPI package, so it is its own id, and no reader of a
    URL raises (#4676)."""
    assert (project_of(text), canonical_id(text, None)) == (None, text)


def test_a_check_records_the_canonical_id_of_its_tool_and_the_hash_of_its_adrs(
    store: InMemoryRoadmapStore,
) -> None:
    number = _item(store)
    adr = Adr(8, "Argo Workflows runs the jobs", "## Considered Options\n\n- **DBOS**: rejected.")
    check = _check(
        store,
        number,
        _facts("https://pypi.org/project/gidgethub", project="github.com/gidgethub/gidgethub"),
        adrs=(adr,),
    )

    apply_alternatives(store, AlternativesPlan(repo=REPO, checks=[check]))

    item = store.item(number)
    assert item is not None
    assert (
        item.job_record.get(AlternativesRecordKey.TOOL_ID),
        item.job_record.get(AlternativesRecordKey.ADR_HASH),
    ) == ("github.com/gidgethub/gidgethub", alternatives.adr_hash_of((adr,)))


# ── The ADRs ──────────────────────────────────────────────────────────────────

# A record that adopts OpenSpec, while two of its rejected options name OpenSpec too (#3258).
ADR_0010 = Adr(
    10,
    "OpenSpec is the spec and change proposal layer",
    "## Considered Options\n\n"
    "- **Adopt OpenSpec and delete the task files** (chosen): one planning format.\n"
    "- **Adopt OpenSpec beside the task files**: rejected. Two sources of truth.\n"
    "- **Keep the task files**: rejected. Planning stays a format every agent must learn.",
)


def test_an_adr_that_chose_the_tool_gives_no_rejected_verdict(
    store: InMemoryRoadmapStore,
) -> None:
    number = _item(store, "Plan each change as a spec delta")

    check = _check(
        store,
        number,
        _facts("https://github.com/Fission-AI/OpenSpec"),
        adrs=(ADR_0010,),
        adr=10,
        tool_name="OpenSpec",
    )

    assert (check.verdict, check.adr) == (Verdict.COVERS, None)


def _repo_adr(number: int) -> Adr:
    path = next((REPO_ROOT / "docs" / "adr").glob(f"{number:04d}-*.md"))
    loaded = adr_of(f"docs/adr/{path.name}", path.read_text(encoding="utf-8"))
    assert loaded is not None
    return loaded


def test_genuine_adr_rejection_stays_ahead_of_inventory(
    store: InMemoryRoadmapStore,
) -> None:
    """ADR 0061 rejects bubblewrap even when the deployed inventory holds bubblewrap (#6441)."""
    number = _item(store, "Run commands safely")
    inventory = Inventory(frozenset(), "RUN apt-get install -y bubblewrap\n")

    check = _check(
        store,
        number,
        _facts(
            "https://github.com/containers/bubblewrap",
            project="github.com/containers/bubblewrap",
        ),
        inventory=inventory,
        adrs=(_repo_adr(61),),
        adr=61,
        tool_name="bubblewrap",
    )

    assert (check.verdict, check.adr) == (Verdict.REJECTED, 61)


def test_own_repository_returns_in_use_before_adr_rejection() -> None:
    """The item's own repository is always `in-use`, even if an ADR is cited (#6441)."""
    store = InMemoryRoadmapStore(repo="dan-petty/devops-cli", is_private=False)
    number = _item(store, "Add CLI check")

    check = _check(
        store,
        number,
        _facts("https://github.com/dan-petty/devops-cli"),
        adrs=(_repo_adr(14),),
        adr=14,
        tool_name="dan-petty/devops-cli",
    )

    assert (check.verdict, check.adr, check.in_repository) == (Verdict.IN_USE, None, True)


@pytest.mark.parametrize(
    ("repo", "adr_number", "tool_url", "tool_name", "expected_verdict"),
    [
        pytest.param(
            "example/roadmap",
            21,
            "https://github.com/kubernetes/kubernetes",
            "kubernetes",
            Verdict.IN_USE,
            id="5524-kubernetes",
        ),
        pytest.param(
            "example/roadmap",
            6,
            "https://github.com/cli/cli",
            "gh",
            Verdict.COVERS,
            id="5323-gh-cli",
        ),
        pytest.param(
            "dan-petty/devops-cli",
            14,
            "https://github.com/dan-petty/devops-cli",
            "devops-cli",
            Verdict.IN_USE,
            id="4719-own-repo",
        ),
    ],
)
def test_replay_of_known_false_rejections_gives_no_rejected(
    repo: str,
    adr_number: int,
    tool_url: str,
    tool_name: str,
    expected_verdict: Verdict,
) -> None:
    """Replays of #5524, #5323 and #4719 with repo ADRs give no `rejected` verdict (#6441)."""
    store = InMemoryRoadmapStore(repo=repo, is_private=False)
    number = _item(store, "Check item")
    inventory = Inventory(frozenset(), "image: ghcr.io/kubernetes/kubernetes:pause-3.9\n")

    check = _check(
        store,
        number,
        _facts(tool_url),
        inventory=inventory,
        adrs=(_repo_adr(adr_number),),
        adr=adr_number,
        tool_name=tool_name,
    )

    assert (check.verdict, check.adr) == (expected_verdict, None)


def _checked(
    store: InMemoryRoadmapStore, title: str, *, adr_hash: str | None, days: int = 2
) -> int:
    """An item that a check `days` ago recorded with `adr_hash`, its body unchanged since."""
    number = _item(store, title)
    item = with_check_block(store, number)
    store.set_marks(
        item,
        {
            AlternativesRecordKey.CHECKED_AT: (NOW - timedelta(days=days)).isoformat(),
            AlternativesRecordKey.BODY_HASH: alternatives.body_hash_of(item.body),
            AlternativesRecordKey.VERDICT: "partly",
            AlternativesRecordKey.ADR_HASH: adr_hash,
        },
    )
    return number


def test_an_item_whose_adr_hash_differs_from_the_adrs_at_head_is_checked_again(
    store: InMemoryRoadmapStore,
) -> None:
    """A check of an item of no skip class read the ADRs: when they changed since, or when the
    check recorded no hash, the item is due. A skip-class item reads no ADR, so a change of them
    leaves it alone."""
    current = _checked(store, "Scan a directory", adr_hash="new")
    changed = _checked(store, "Run durable jobs", adr_hash="old")
    unrecorded = _checked(store, "Watch the webhooks", adr_hash=None)
    skip_class = _checked(store, "docs(roadmap): explain the check", adr_hash=None)

    selection = select_items(
        store,
        item_number=None,
        limit=5,
        recheck_days=30,
        retry_days=3,
        now=NOW,
        adr_hash="new",
    )

    assert (
        [item.number for item in selection.selected],
        [item.number for item in selection.current],
    ) == ([changed, unrecorded], [current, skip_class])


# ── The census replay ─────────────────────────────────────────────────────────


def _census() -> dict[str, Any]:
    census: dict[str, Any] = json.loads(CENSUS.read_text(encoding="utf-8"))
    return census


def _project(url: str, census: dict[str, Any]) -> str | None:
    """The GitHub project of the tool at `url`: its own for a repository, else the one that the
    PyPI record of the package names, as the census recorded it."""
    return project_of(url) or census["pypi_projects"].get(url.rsplit("/", 1)[-1])


def test_the_tool_strings_of_the_census_map_to_at_most_81_canonical_ids() -> None:
    census = _census()

    ids = {canonical_id(tool["url"], _project(tool["url"], census)) for tool in census["tools"]}

    assert (len(census["tools"]), len(ids)) == (88, 81)


def test_the_census_tools_in_use_give_in_use_with_no_model_call(
    store: InMemoryRoadmapStore, web: WebFake, tmp_path: Path
) -> None:
    """Every tool in the 40-item measured target set gives `in-use` against the owner-approved
    floor (`_CENSUS_FLOOR = 40`). The fixture holds only structured deployed reference lines."""
    census = _census()
    assert "deployed_words" not in census
    store.seed_dependencies(*census["purls"])
    for rel_path, lines in census["deployed_files"].items():
        path = tmp_path / rel_path
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    for project, packages in census["deps_dev"].items():
        _deps_dev(web, project, *map(tuple, packages))
    inventory = read_inventory(store, tmp_path, census["paths"])

    found = {
        item["number"]: inventory.uses(item["url"], _project(item["url"], census))
        for item in census["items"]
    }

    target = [item["number"] for item in census["items"] if item["target"]]
    new = [item["number"] for item in census["items"] if not item["used"]]
    assert (
        len(target),
        sum(found[number] for number in target) >= _CENSUS_FLOOR,
        [number for number in target if not found[number]],
        [number for number in new if found[number]],
    ) == (40, True, [], [3041, 3443, 3612, 3932])


@pytest.mark.parametrize(
    ("url", "purl", "verdict"),
    [
        pytest.param(
            "https://github.com/python/cpython",
            "pkg:pypi/httpx@0.28.1",
            Verdict.COVERS,
            id="python-covers",
        ),
        pytest.param(
            "https://github.com/python/cpython",
            "pkg:pypi/httpx@0.28.1",
            Verdict.PARTLY,
            id="python-partly",
        ),
        pytest.param(
            "https://github.com/golang/go",
            "pkg:golang/github.com/spf13/cobra@1.8.0",
            Verdict.COVERS,
            id="go",
        ),
        pytest.param(
            "https://github.com/rust-lang/rust",
            "pkg:cargo/serde@1.0.210",
            Verdict.COVERS,
            id="rust",
        ),
        pytest.param(
            "https://github.com/ruby/ruby",
            "pkg:gem/rails@7.2.0",
            Verdict.COVERS,
            id="ruby",
        ),
        pytest.param(
            "https://github.com/dotnet/runtime",
            "pkg:nuget/Newtonsoft.Json@13.0.3",
            Verdict.COVERS,
            id="dotnet",
        ),
        pytest.param(
            "https://github.com/nodejs/node",
            "pkg:npm/zod@3.23.0",
            Verdict.COVERS,
            id="node",
        ),
    ],
)
def test_standard_library_of_a_used_language_gets_in_use(
    store: InMemoryRoadmapStore, web: WebFake, url: str, purl: str, verdict: Verdict
) -> None:
    store.seed_dependencies(purl)
    number = _item(store)

    check = _check(
        store,
        number,
        _facts(url),
        inventory=read_inventory(store, None, PATHS),
        verdict=verdict,
    )

    assert (
        check.verdict,
        IN_REPOSITORY in check.new_body.splitlines(),
        web.requested,
    ) == (Verdict.IN_USE, True, [])


@pytest.mark.parametrize(
    ("url", "rel_path", "content"),
    [
        pytest.param(
            "https://github.com/python/cpython",
            "k8s/helper.py",
            "x = 1\n",
            id="python-suffix",
        ),
        pytest.param(
            "https://github.com/golang/go",
            "k8s/init.go",
            "package main\n",
            id="go-suffix",
        ),
        pytest.param(
            "https://github.com/nodejs/node",
            "k8s/check.mjs",
            "export const ok = true;\n",
            id="node-mjs-suffix",
        ),
    ],
)
def test_standard_library_gets_in_use_from_deployed_file_suffix_without_sbom(
    store: InMemoryRoadmapStore,
    web: WebFake,
    tmp_path: Path,
    url: str,
    rel_path: str,
    content: str,
) -> None:
    file = tmp_path / rel_path
    file.parent.mkdir(parents=True, exist_ok=True)
    file.write_text(content, encoding="utf-8")
    number = _item(store)

    check = _check(store, number, _facts(url), inventory=read_inventory(store, tmp_path, PATHS))

    assert (check.verdict, web.requested) == (Verdict.IN_USE, [])


def test_third_party_tool_in_a_used_language_keeps_covers(
    store: InMemoryRoadmapStore, web: WebFake
) -> None:
    store.seed_dependencies("pkg:pypi/httpx@0.28.1")
    web.content(
        DEFAULT_DEPS_DEV_PROJECT_URL.format(project="github.com%2Fsqlalchemy%2Fsqlalchemy"),
        json.dumps({"versions": []}).encode(),
    )
    number = _item(store)

    check = _check(
        store,
        number,
        _facts("https://github.com/sqlalchemy/sqlalchemy"),
        inventory=read_inventory(store, None, PATHS),
    )

    assert check.verdict is Verdict.COVERS


def test_standard_library_without_a_language_signal_keeps_covers(
    store: InMemoryRoadmapStore, web: WebFake, tmp_path: Path
) -> None:
    (tmp_path / "k8s").mkdir()
    (tmp_path / "k8s" / "deploy.yaml").write_text("kind: ConfigMap\n", encoding="utf-8")
    number = _item(store)

    check = _check(
        store,
        number,
        _facts("https://github.com/python/cpython"),
        inventory=read_inventory(store, tmp_path, PATHS),
    )

    assert (check.verdict, web.requested) == (Verdict.COVERS, [])
