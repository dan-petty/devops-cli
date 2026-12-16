"""Tests for the skip rules of devops_cli.roadmap.steps.docs_audit_claims: false findings of the claims check (#10246).

Each fixture is the sentence of a repository that the live plan run of #5161 judged false. Each skip rule has a control
that keeps its finding.
"""

from __future__ import annotations

import re
from pathlib import Path

from devops_cli.roadmap.steps.docs_audit_claim_scope import DocScope
from devops_cli.roadmap.steps.docs_audit_claims import collect_claim_groups

REPO = "example/project"
_SPEC = "openspec/specs/demo/spec.md"
_CLAIMED_PATH_RE = re.compile(r"Claimed path `([^`]+)`")
_COMMAND_RE = re.compile(r"\(`([^`]+)`\)$")


def _write(root: Path, files: dict[str, str]) -> None:
    for rel, text in files.items():
        target = root / rel
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(text, encoding="utf-8")


def _spec(body: str) -> str:
    return f"# demo Specification\n\n## Requirements\n\n### Requirement: Demo\n{body}\n"


def _findings(root: Path, *, guides: tuple[str, ...] = ("README.md",)) -> list[tuple[str, str]]:
    """Return `(location, claimed path or command)` of each finding of the claims check."""
    out: list[tuple[str, str]] = []
    for group in collect_claim_groups(REPO, root, guides):
        for finding in group.findings:
            path = _CLAIMED_PATH_RE.search(finding.text)
            command = _COMMAND_RE.search(finding.text)
            claimed = path.group(1) if path else command.group(1) if command else finding.text
            out.append((finding.location, claimed))
    return out


def _claimed(root: Path, *, guides: tuple[str, ...] = ("README.md",)) -> list[str]:
    return [claimed for _location, claimed in _findings(root, guides=guides)]


def test_a_path_that_a_commit_pins_gives_no_finding(tmp_path: Path) -> None:
    """A permalink at a commit stays true after a later change removes the file (class 1)."""
    _write(
        tmp_path,
        {
            "docs/other.md": "# Other\n",
            _SPEC: _spec(
                "The header of the shipped `catalog.yaml` SHALL cite the permalink of the Queries of "
                "`docs/SRE.md` at commit 6eae498088b2ff86a06883638e50b1a4fe3ad11a (SRE Q1 to Q16) and of "
                "`docs/K8S_PERFORMANCE.md` of PR #5492 at commit d0f6e42d117badb5f5b68d47eb25a74e33f01609 "
                "(Kubernetes Q2 to Q22)."
            ),
        },
    )

    assert _claimed(tmp_path) == []


def test_a_span_with_no_pin_keeps_its_finding_next_to_a_pinned_span(tmp_path: Path) -> None:
    """A pin binds to the span that it follows, not to the whole sentence (class 1 control)."""
    _write(
        tmp_path,
        {
            "docs/other.md": "# Other\n",
            _SPEC: _spec(
                "The header SHALL cite `docs/GONE.md` and `docs/SRE.md` at commit "
                "6eae498088b2ff86a06883638e50b1a4fe3ad11a."
            ),
        },
    )

    assert _claimed(tmp_path) == ["docs/GONE.md"]


def test_a_word_that_looks_like_a_hash_is_no_pin(tmp_path: Path) -> None:
    """A hash holds a decimal digit, so `at commit defaced` pins nothing (class 1 control)."""
    _write(
        tmp_path,
        {"docs/other.md": "# Other\n", "README.md": "Read `docs/GONE.md` at commit defaced.\n"},
    )

    assert _claimed(tmp_path) == ["docs/GONE.md"]


def test_a_command_that_reads_a_path_keeps_its_finding(tmp_path: Path) -> None:
    """No shape tells a path that a tool reads in a scanned repository from a stale path (class 2).

    The sentence is the repository example. The finding stays, and the judge of the finding decides it.
    """
    _write(
        tmp_path,
        {
            ".devcontainer/image/devcontainer-lock.json": "{}\n",
            _SPEC: _spec(
                "`devops research inventory` SHALL read the devcontainer lock "
                "`.devcontainer/devcontainer-lock.json` and the lock "
                "`.devcontainer/<folder>/devcontainer-lock.json` of each configuration folder."
            ),
        },
    )

    assert _claimed(tmp_path) == [".devcontainer/devcontainer-lock.json"]


def test_a_path_of_an_entry_that_names_its_repository_gives_no_finding(tmp_path: Path) -> None:
    """The keys `repo` and `path` of an entry make the path a path inside that repository (class 3)."""
    _write(
        tmp_path,
        {
            "tf/modules/main.tf": "\n",
            _SPEC: _spec(
                "`devops tf drift-stacks` SHALL print the `repo` and the `path` of each `tf.stacks` entry "
                "that has a `repo` and a `path` under `tf/github/`."
            ),
        },
    )

    assert _claimed(tmp_path) == []


def test_a_path_in_a_sentence_with_only_a_path_key_keeps_its_finding(tmp_path: Path) -> None:
    """One key is no pair: `path` alone says nothing about another repository (class 3 control)."""
    _write(
        tmp_path,
        {
            "tf/modules/main.tf": "\n",
            _SPEC: _spec("The command SHALL print the `path` of each entry under `tf/github/`."),
        },
    )

    assert _claimed(tmp_path) == ["tf/github/"]


def test_a_command_in_a_prohibition_gives_no_finding(tmp_path: Path) -> None:
    """A sentence with `SHALL NOT` forbids the command and claims nothing about it (class 4)."""
    _write(
        tmp_path,
        {
            _SPEC: _spec(
                "The alias file `zsh/aliases.zsh` SHALL define no alias for a command that the `devops` CLI "
                "no longer provides. It SHALL NOT contain the text `devops nosuchcommand` and SHALL NOT "
                "define the alias `dci`."
            ),
        },
    )

    assert _claimed(tmp_path) == []


def test_a_command_in_a_sentence_with_another_negation_keeps_its_finding(tmp_path: Path) -> None:
    """`and no load line` negates another noun, so the command of the scenario is still a claim (class 4 control)."""
    _write(
        tmp_path,
        {
            _SPEC: _spec(
                "#### Scenario: A scenario line\n"
                "- **WHEN** a developer runs `devops nosuchcommand`, whose case filters output with return "
                "code 2 and no load line"
            ),
        },
    )

    assert _claimed(tmp_path) == ["devops nosuchcommand"]


def test_a_table_column_of_the_caller_gives_no_finding(tmp_path: Path) -> None:
    """The header `Config file of the caller` gives the path of each cell of its column to the caller (class 5)."""
    _write(
        tmp_path,
        {
            ".github/workflows/ci.yml": "name: CI\n",
            "README.md": (
                "# Workflows\n\n"
                "| Linter | Files | Config file of the caller |\n"
                "| --- | --- | --- |\n"
                "| actionlint | The workflows of `.github/workflows/` | `.github/actionlint.yaml` |\n"
            ),
        },
    )

    assert _claimed(tmp_path) == []


def test_only_the_column_of_the_caller_is_skipped(tmp_path: Path) -> None:
    """A missing path of another column of the same table still gives its finding (class 5 control)."""
    _write(
        tmp_path,
        {
            ".github/workflows/ci.yml": "name: CI\n",
            "README.md": (
                "# Workflows\n\n"
                "| Linter | Files | Config file of the caller |\n"
                "| --- | --- | --- |\n"
                "| actionlint | The workflows of `.github/gone/` | `.github/actionlint.yaml` |\n"
            ),
        },
    )

    assert _claimed(tmp_path) == [".github/gone/"]


def test_a_caller_that_names_a_setting_in_a_file_gives_no_finding(tmp_path: Path) -> None:
    """A sentence with a caller as its subject and `in` before the path places the path in the caller (class 5)."""
    _write(
        tmp_path,
        {
            ".github/workflows/ci.yml": "name: CI\n",
            "README.md": (
                "A caller that writes the label of its own runner in a workflow names it in\n"
                "`.github/actionlint.yaml` (`self-hosted-runner.labels`). The job needs Docker.\n"
            ),
        },
    )

    assert _claimed(tmp_path) == []


def test_a_path_that_a_caller_uses_keeps_its_finding(tmp_path: Path) -> None:
    """The object of a caller is a path of this repository: the callers pass a value to a workflow of it (class 5 control)."""
    _write(
        tmp_path,
        {
            ".github/workflows/ci.yml": "name: CI\n",
            "README.md": "The callers of `.github/workflows/gone.yml` pass this value.\n",
        },
    )

    assert _claimed(tmp_path) == [".github/workflows/gone.yml"]


def test_a_path_of_the_caller_gives_no_finding(tmp_path: Path) -> None:
    """The words `of the caller` after the path give it to the caller (class 5)."""
    _write(
        tmp_path,
        {
            ".github/workflows/labels.yml": "name: Labels\n",
            "README.md": (
                "`.github/workflows/labels.yml` (`on: workflow_call`) syncs the labels of the file "
                "`.github/labels.yml`\nof the caller with the labels of the template.\n"
            ),
        },
    )

    assert _claimed(tmp_path) == []


def test_a_folder_of_the_repository_itself_keeps_its_finding(tmp_path: Path) -> None:
    """`of the repository` names no other owner (class 6 control)."""
    _write(
        tmp_path,
        {
            "k8s/base.yaml": "kind: List\n",
            "README.md": "A services entry is one YAML file in the folder `k8s/gone/` of the repository.\n",
        },
    )

    assert _claimed(tmp_path) == ["k8s/gone/"]


def test_a_path_of_an_upstream_product_gives_no_finding(tmp_path: Path) -> None:
    """A capitalized product name after `of` gives the path to that product (class 6)."""
    _write(
        tmp_path,
        {
            "docs/index.md": "# Index\n",
            "README.md": (
                "It reads the update settings from the annotations of each Application "
                "(`docs/configuration/applications.md` of Image Updater). For an entry with images, it writes "
                "the annotations.\n"
            ),
        },
    )

    assert _claimed(tmp_path) == []


def test_a_named_object_of_the_repository_keeps_its_finding(tmp_path: Path) -> None:
    """`of Application` followed by a code span names an object, not a product (class 6 control)."""
    _write(
        tmp_path,
        {
            "k8s/base.yaml": "kind: List\n",
            _SPEC: _spec("The lint builds the path source `k8s/gone/` of Application `backup`."),
        },
    )

    assert _claimed(tmp_path) == ["k8s/gone/"]


def test_a_path_that_an_argo_source_reads_through_a_ref_gives_no_finding(tmp_path: Path) -> None:
    """`through the ref` names another repository, as `via ref` does (class 6)."""
    _write(
        tmp_path,
        {
            "k8s/base.yaml": "kind: List\n",
            "README.md": (
                "Each git source names this repository, with two exceptions:\n\n"
                "- Application `prometheus` reads the product rules "
                "`k8s/devops/monitoring/prometheus-rules-values.yaml` through the ref `product`.\n"
            ),
        },
    )

    assert _claimed(tmp_path) == []


def test_a_folder_that_the_first_paragraph_gives_to_another_repository_gives_no_finding(
    tmp_path: Path,
) -> None:
    """A statement in the first paragraph holds for each later sentence of the document (class 6)."""
    _write(
        tmp_path,
        {
            "k8s/bases/service.yaml": "kind: List\n",
            "README.md": (
                "# Service repositories\n\n"
                "A services entry is one YAML file in the folder `k8s/services/` of the environment "
                "repository of the consumer.\n\n"
                "## Services entry\n\n"
                "Each file in `k8s/services/` holds one services entry.\n"
            ),
        },
    )

    assert _claimed(tmp_path) == []


def test_a_later_paragraph_sets_no_rule_for_the_document(tmp_path: Path) -> None:
    """Only the first paragraph carries the statement: a later mention in another paragraph keeps its finding (class 6 control)."""
    _write(
        tmp_path,
        {
            "k8s/bases/service.yaml": "kind: List\n",
            "README.md": (
                "This guide names the base of the platform.\n\n"
                "A services entry is one YAML file in the folder `k8s/services/` of the environment "
                "repository of the consumer.\n\n"
                "Each file in `k8s/services/` holds one services entry.\n"
            ),
        },
    )

    assert _findings(tmp_path) == [("README.md:5", "k8s/services/")]


def test_a_sentence_that_says_a_repository_lacks_a_file_gives_no_finding(tmp_path: Path) -> None:
    """`lacks` is an absence verb: the sentence names the file to say what happens without it (class 7)."""
    _write(
        tmp_path,
        {
            ".github/workflows/ci.yml": "name: CI\n",
            "pyproject.toml": "[project]\n",
            _SPEC: _spec(
                "When a managed repository listed in `service.repos` lacks `.github/roadmap.toml`, "
                "`service_job` SHALL raise a `ConfigurationError` specifying the missing path."
            ),
        },
    )

    assert _claimed(tmp_path) == []


def test_a_sentence_that_requires_a_file_keeps_its_finding(tmp_path: Path) -> None:
    """The same file named in a positive requirement is a claim, so the finding stays (class 7 control)."""
    _write(
        tmp_path,
        {
            ".github/workflows/ci.yml": "name: CI\n",
            "pyproject.toml": "[project]\n",
            _SPEC: _spec("Each managed repository SHALL hold `.github/roadmap.toml`."),
        },
    )

    assert _claimed(tmp_path) == [".github/roadmap.toml"]


def test_the_scope_of_a_span_is_its_sentence_and_the_words_around_it() -> None:
    """A sentence ends at a full stop that a capital letter follows, and the span splits it in two."""
    scope = DocScope(
        "A caller names it in\n`.github/x.yaml` (`a.b`). The job needs Docker.\n\nAnother paragraph.\n"
    ).scope(2, ".github/x.yaml")

    assert scope.sentence == "A caller names it in `.github/x.yaml` (`a.b`)."
    assert scope.before == "A caller names it in"
    assert scope.until_next_span == " ("
    assert scope.header == ""


def test_the_scope_of_a_table_cell_holds_the_header_of_its_column() -> None:
    """The cell of a table gives its own text, and its column gives the header."""
    scope = DocScope(
        "| Linter | Config file of the caller |\n| --- | --- |\n| a | `.shellcheckrc` |\n"
    ).scope(3, ".shellcheckrc")

    assert (scope.sentence, scope.header) == ("`.shellcheckrc`", "Config file of the caller")


def test_the_scope_of_a_line_that_no_block_holds_is_the_line() -> None:
    """A line that Markdown parses as no paragraph, heading or cell gives the line as its sentence."""
    assert DocScope("<div>`a/b.md`</div>\n").scope(1, "a/b.md").sentence == "<div>`a/b.md`</div>"
