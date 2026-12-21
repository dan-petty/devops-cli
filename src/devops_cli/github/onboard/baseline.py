"""The baseline of a repository: the Copier template of the template repository at one ref.

The ref is `--template-ref`, else `_commit` of `.copier-answers.yml` of the repository, else the
latest release tag of the template repository, read at run time, so no tag is written here. The
command runs the `copier` program: the Copier library needs `jinja2-ansible-filters`, which is GPL3,
and the template uses its filter `regex_search`. Copier clones the template over HTTPS and renders
it into a temporary folder, with no `--trust`, because the template has no tasks. The rendered
`github/repository.yaml` is the settings baseline. It must match the schema
`templates/github-repository.schema.json` when the template holds that file at the same ref
(dan-petty/github-workflows#229 removed it, #10340). With no schema, a Pydantic model checks the
shape of the keys that row 10 reads. The rendered files and
the agent files of `devops ai agents --template` are the source of the template pull request,
which holds the files that the repository lacks.
`read_repository_settings` reads the `github/repository.yaml` that the repository holds on its
default branch and checks it in the same way (#7423).
"""

from __future__ import annotations

import json
import re
import shutil
import tempfile
import threading
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

import yaml
from pydantic import BaseModel, ValidationError

from devops_cli.config.constants import CONST_MAX_ERROR_DETAIL_LENGTH
from devops_cli.config.yaml_errors import load_yaml, parse_config_yaml
from devops_cli.core.process import run_subprocess
from devops_cli.exceptions import DevOpsCLIError
from devops_cli.github.onboard.model import DOC_COPIER, AgentStep, AnswerEntry, PersonStep
from devops_cli.lang import ERRORS
from devops_cli.security.sanitizer import mask_secrets

if TYPE_CHECKING:
    from devops_cli.github.onboard.model import OnboardOptions
    from devops_cli.github.session import GitHubSession

ANSWERS_FILE: Final[str] = ".copier-answers.yml"
RELEASE_PLEASE_CONFIG: Final[str] = "release-please-config.json"
SETTINGS_FILE: Final[str] = "github/repository.yaml"
LABELS_FILE: Final[str] = ".github/labels.yml"
_SCOPE_PREFIX: Final[str] = "scope/"
_TEMPLATE_SCOPES: Final[frozenset[str]] = frozenset({"ci", "deps", "docs"})
_SCHEMA_PATH: Final[str] = "templates/github-repository.schema.json"
_COPIER: Final[str] = "copier"
# One install that the Copier documents name; it brings the GPL3 filters with the program.
_COPIER_INSTALL: Final[str] = "uv tool install copier"
# A clone of the template and a render took a few seconds on 2026-11-22; the bound stops a hang.
_COPIER_TIMEOUT_SECONDS: Final[float] = 300.0
# Copier keeps one mirror of the template for all renders, and refreshes it with no lock. Renders at
# once, for example the lanes of the Service, then fail on a ref that another render moved (#10890).
_COPIER_LOCK: Final[threading.Lock] = threading.Lock()
# The start of a line of a plumbum error: the indent, an optional label and the `| ` marker that
# comes before the text of the child process. Only this start goes, never a `| ` in the text.
_PLUMBUM_PREFIX: Final[re.Pattern[str]] = re.compile(
    r"^\s*(?P<command>Command line:)?(?:Stdout:|Stderr:)?\s*(?:\| )?"
)


# The shape of the keys that row 10 reads, for a ref with no schema: a person can change the
# settings file of a repository by hand. Each model ignores the other keys.
class _CheckShape(BaseModel):
    context: str


class _ParametersShape(BaseModel):
    required_status_checks: list[_CheckShape] = []


class _RuleShape(BaseModel):
    type: str
    parameters: _ParametersShape = _ParametersShape()


class _RulesetShape(BaseModel):
    name: str
    rules: list[_RuleShape] = []


class _SettingsShape(BaseModel):
    rulesets: list[_RulesetShape] = []


class BaselineUnreadableError(DevOpsCLIError):
    """The baseline cannot be read: no ref, no `copier` program, a failed render, or a settings
    file that the schema refuses. `step` is the person step that makes it readable, if any.
    `output` is the full masked output of a failed render, which the layer that handles the error
    logs, so the cause of the failure survives."""

    error_code = "ONBOARD_BASELINE_UNREADABLE"

    def __init__(
        self,
        message: str,
        *,
        step: PersonStep | None = None,
        agent_step: AgentStep | None = None,
        output: str = "",
    ) -> None:
        self.step = step
        self.agent_step = agent_step
        self.output = output
        super().__init__(message)


class AnswerFlagError(DevOpsCLIError):
    """A flag gives an answer that differs from `.copier-answers.yml` of the repository."""

    error_code = "ONBOARD_ANSWER_DIFFERS"
    exit_code = 2


@dataclass(frozen=True)
class Baseline:
    """The rendered template: its ref, the answers of the render, each file by path, the
    settings of `github/repository.yaml`, and the text of the schema of the settings at the
    ref."""

    ref: str
    answers: dict[str, Any]
    files: dict[str, str]
    settings: dict[str, Any]
    schema_text: str | None

    @property
    def release_flow(self) -> bool:
        """Whether the Copier answer `release_flow` of the render is true."""
        return bool(self.answers.get("release_flow"))


def _scope_set(scopes: str | tuple[str, ...]) -> frozenset[str]:
    """The scope names of a comma-separated answer or of the flags."""
    items = scopes.split(",") if isinstance(scopes, str) else scopes
    return frozenset(item.strip() for item in items if item.strip())


def read_answers(session: GitHubSession, repo: str, ref: str) -> dict[str, Any] | None:
    """The answers of `.copier-answers.yml` on `ref` of `repo`, or None when the file is absent."""
    text = session.client.get_file_at(repo, ANSWERS_FILE, ref)
    if text is None:
        return None
    loaded = yaml.safe_load(text)
    if not isinstance(loaded, dict):
        raise BaselineUnreadableError(f"{ANSWERS_FILE} of {repo} holds no mapping of answers.")
    return loaded


def check_answer_flags(answers: dict[str, Any] | None, options: OnboardOptions) -> None:
    """Refuse a flag that gives another value than `.copier-answers.yml`: after the first render,
    the file holds the answers, and `copier update` changes them."""
    if answers is None:
        return
    differing: list[str] = []
    if options.scopes and _scope_set(options.scopes) != _scope_set(str(answers.get("scopes", ""))):
        differing.append("--scope")
    if options.release_flow is not None and options.release_flow != bool(
        answers.get("release_flow")
    ):
        differing.append("--release-flow")
    if options.release_type is not None and options.release_type != answers.get("release_type"):
        differing.append("--release-type")
    if options.template_ref is not None and options.template_ref != answers.get("_commit"):
        differing.append("--template-ref")
    if differing:
        raise AnswerFlagError(
            f"{', '.join(differing)} differs from {ANSWERS_FILE} of {options.repo.display}. The "
            "file holds the answers after the first render: change one with `copier update "
            "--data <question>=<answer>`, and Renovate brings each new tag."
        )


def resolve_ref(
    session: GitHubSession, template: str, options: OnboardOptions, answers: dict[str, Any] | None
) -> str:
    """The template ref: the flag, else `_commit` of the answers, else the latest release tag."""
    if options.template_ref:
        return options.template_ref
    if answers and answers.get("_commit"):
        return str(answers["_commit"])
    try:
        release = session.rest("GET", f"/repos/{template}/releases/latest")
    except DevOpsCLIError as exc:
        raise BaselineUnreadableError(
            f"The template repository {template} has no latest release to render: {exc}"
        ) from exc
    tag = release.get("tag_name") if isinstance(release, dict) else None
    if not tag:
        raise BaselineUnreadableError(f"The latest release of {template} names no tag.")
    return str(tag)


def _derive_release_type(config_text: str) -> str | None:
    """The `release-type` string of `release-please-config.json`, or `BaselineUnreadableError`."""
    try:
        parsed = json.loads(config_text)
    except json.JSONDecodeError as exc:
        raise BaselineUnreadableError(
            f"{RELEASE_PLEASE_CONFIG} is not valid JSON ({exc.msg}); pass `--release-type` to "
            "override or fix the file."
        ) from exc
    if not isinstance(parsed, dict):
        raise BaselineUnreadableError(
            f"{RELEASE_PLEASE_CONFIG} holds no JSON object; pass `--release-type` to override or "
            "fix the file."
        )
    value = parsed.get("release-type")
    if isinstance(value, str) and value.strip():
        return value.strip()
    return None


def labels_from_yaml(labels_text: str | None) -> tuple[str, ...]:
    """Label names parsed from `.github/labels.yml`, or an empty tuple if absent or non-list."""
    if labels_text is None:
        return ()
    try:
        raw = yaml.safe_load(labels_text)
    except yaml.YAMLError:
        return ()
    if not isinstance(raw, list):
        return ()
    return tuple(
        str(entry["name"]) for entry in raw if isinstance(entry, dict) and entry.get("name")
    )


def derive_answers(config_text: str | None, labels: Iterable[str]) -> dict[str, Any]:
    """Derive Copier answers from `release-please-config.json` and `scope/*` labels (#7406, #7309)."""
    derived: dict[str, Any] = {}
    if config_text is not None:
        release_type = _derive_release_type(config_text)
        if release_type is not None:
            derived["release_type"] = release_type
    scopes = sorted(
        {
            scope
            for name in labels
            if name.startswith(_SCOPE_PREFIX)
            and (scope := name.removeprefix(_SCOPE_PREFIX).strip())
            and scope not in _TEMPLATE_SCOPES
        }
    )
    if scopes:
        derived["scopes"] = ",".join(scopes)
    return derived


def render_answers(
    answers: dict[str, Any] | None,
    options: OnboardOptions,
    *,
    plan_limited: bool,
    derived: Mapping[str, Any] | None = None,
) -> dict[str, Any]:
    """The answers of the render: those of `.copier-answers.yml`, else flags over derived facts. A
    private repository on the Free plan gets no release flow, also with `--release-flow`, because
    it can have no environment (D2). Any other repository gets it unless `--no-release-flow` is
    given."""
    if answers is not None:
        return {key: value for key, value in answers.items() if not key.startswith("_")}
    derived_map = derived or {}
    release_flow = not plan_limited and options.release_flow is not False
    scopes = options.scopes or _scope_set(str(derived_map.get("scopes", "")))
    given: dict[str, Any] = {
        "scopes": ",".join(sorted(_scope_set(tuple(scopes)))),
        "release_flow": release_flow,
    }
    raw_derived_type = derived_map.get("release_type")
    release_type = options.release_type or (
        str(raw_derived_type).strip() if isinstance(raw_derived_type, str) else ""
    )
    if release_flow and release_type:
        given["release_type"] = release_type
    return given


def answer_sources(
    answers: dict[str, Any] | None,
    options: OnboardOptions,
    *,
    plan_limited: bool,
    derived: Mapping[str, Any] | None = None,
) -> tuple[AnswerEntry, ...]:
    """Pair each rendered Copier answer with its source (`option`, `repository`, or `default`)."""
    rendered = render_answers(answers, options, plan_limited=plan_limited, derived=derived)
    if answers is not None:
        return tuple(
            AnswerEntry(key, _data_value(value), "repository")
            for key, value in sorted(rendered.items())
        )
    derived_map = derived or {}
    sources: dict[str, str] = {
        "scopes": "option"
        if options.scopes
        else ("repository" if "scopes" in derived_map else "default"),
        "release_flow": (
            "option"
            if options.release_flow is not None and not (plan_limited and options.release_flow)
            else "default"
        ),
        "release_type": (
            "option"
            if options.release_type
            else ("repository" if derived_map.get("release_type") else "default")
        ),
    }
    return tuple(
        AnswerEntry(key, _data_value(value), sources.get(key, "default"))
        for key, value in sorted(rendered.items())
    )


def _data_value(value: Any) -> str:
    """An answer as `copier --data` takes it: YAML for a bool, the text for a string."""
    if isinstance(value, bool):
        return "true" if value else "false"
    return str(value)


def _copier_argv(
    program: str, template: str, ref: str, answers: dict[str, Any], dest: Path
) -> list[str]:
    """The argv of the render of `template` at `ref` into the empty folder `dest`."""
    argv = [program, "copy", "--vcs-ref", ref, "--defaults", "--quiet"]
    for key, value in sorted(answers.items()):
        argv.extend(["--data", f"{key}={_data_value(value)}"])
    return [*argv, f"https://github.com/{template}.git", str(dest)]


def _read_tree(root: Path) -> dict[str, str]:
    """Each file under `root` as its relative POSIX path and text, without `.git`."""
    files: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        if path.is_file() and ".git" not in relative.parts:
            files[relative.as_posix()] = path.read_text(encoding="utf-8")
    return files


def _detail_line(line: str) -> str:
    """`line` without the indent of plumbum: the leading whitespace, an optional `Stdout:` or
    `Stderr:` label, and the `| ` that comes before the text of the child process. A
    `Command line:` label stays, and its `| ` goes. A `| ` inside the text stays."""
    return _PLUMBUM_PREFIX.sub(
        lambda match: "Command line: " if match["command"] else "", line, count=1
    ).strip()


def _error_detail(masked: str) -> str:
    """The detail of a failed render, taken from the masked output.

    Each line that starts with `error:` or `fatal:` comes first, then each `Command line:` line,
    because copier does not catch a failed git call and the last line of its plumbum text can be
    a fetched ref. The error line comes before the cut, so the cut keeps the cause. When the
    output holds no such line, the last line stays, which names the error of a program that
    writes no `error:` line.
    """
    lines = [_detail_line(line) for line in masked.splitlines()]
    errors = [line for line in lines if line.startswith(("error:", "fatal:"))]
    command = [line for line in lines if line.startswith("Command line:")]
    said = " ".join([*errors, *command]) or (lines[-1] if lines else "")
    return mask_secrets(said)[:CONST_MAX_ERROR_DETAIL_LENGTH]


def _render(program: str, template: str, ref: str, answers: dict[str, Any], dest: Path) -> None:
    """Render `template` at `ref` into `dest`.

    Raises `BaselineUnreadableError` when the render fails. The error keeps the full masked
    output, which the layer that handles the error logs.
    """
    argv = _copier_argv(program, template, ref, answers, dest)
    with _COPIER_LOCK:
        result = run_subprocess(argv, timeout=_COPIER_TIMEOUT_SECONDS, quiet=True)
    if result.returncode != 0:
        masked = mask_secrets((result.stderr or result.stdout or "").strip())
        raise BaselineUnreadableError(
            f"copier could not render {template} at {ref} (exit {result.returncode}): "
            f"{_error_detail(masked)}",
            output=masked,
        )


def _checked_settings(settings: Any, schema_text: str | None, name: str) -> dict[str, Any]:
    """`settings`, the content of the settings file `name`: a mapping that matches the schema of
    the template, or with no schema, the shape that row 10 reads."""
    if schema_text is not None:
        # jsonschema ships no type information.
        from jsonschema.validators import validator_for  # type: ignore[import-untyped]

        schema = json.loads(schema_text)
        errors = sorted(validator_for(schema)(schema).iter_errors(settings), key=str)
        if errors:
            detail = errors[0].message[:CONST_MAX_ERROR_DETAIL_LENGTH]
            raise BaselineUnreadableError(f"{name} does not match {_SCHEMA_PATH}: {detail}")
    if not isinstance(settings, dict):
        raise BaselineUnreadableError(f"{name} holds no mapping of settings.")
    if schema_text is None:
        try:
            _SettingsShape.model_validate(settings)
        except ValidationError as exc:
            # The location holds keys of the models and indexes only, so no content of the file
            # reaches the message or the traceback.
            where = ".".join(str(part) for part in exc.errors()[0]["loc"])
            raise BaselineUnreadableError(f"{name} has a wrong shape at {where}.") from None
    return settings


def read_repository_settings(
    session: GitHubSession, repo: str, branch: str, baseline: Baseline
) -> dict[str, Any] | None:
    """The settings of the `github/repository.yaml` that `repo` holds on `branch`, checked against
    the schema of the baseline, if it has one, or None when the branch holds no such file (#7423).

    A person can change the file after the render, so a file that is not YAML raises
    `ConfigurationError` with no text of the file, and a file that the schema refuses raises
    `BaselineUnreadableError`.
    """
    text = session.client.get_file_at(repo, SETTINGS_FILE, branch)
    if text is None:
        return None
    name = f"{SETTINGS_FILE} of {repo} on {branch}"
    settings = load_yaml(
        lambda: parse_config_yaml(text), name=name, action=ERRORS.config.not_yaml_read
    )
    return _checked_settings(settings, baseline.schema_text, name)


def render_baseline(
    session: GitHubSession,
    template: str,
    repo_name: str,
    ref: str,
    answers: dict[str, Any],
) -> Baseline:
    """Render the template at `ref` with `answers`, find the files that the repository owns, add
    the agent files, and read the settings.

    Raises `BaselineUnreadableError` when `copier` is not on PATH, the render fails, or the
    settings file is not a mapping or does not match the schema.
    """
    from devops_cli.ai.instruction_generator import scaffold_agent_instructions

    program = shutil.which(_COPIER)
    if program is None:
        raise BaselineUnreadableError(
            "The program copier is not on PATH.",
            agent_step=AgentStep(
                text="Install `copier` on this workstation or run inside the devtools image",
                command=_COPIER_INSTALL,
                limit="at most 2 tries",
                review="a second agent checks `copier --version` exits 0 and no row stays `not readable`",
                document=DOC_COPIER,
            ),
        )
    with tempfile.TemporaryDirectory(prefix="onboard-") as folder:
        # The folder has the name of the repository, which a template can read.
        dest = Path(folder) / "render" / repo_name
        _render(program, template, ref, answers, dest)
        scaffold_agent_instructions(dest, force=False, template=True)
        files = _read_tree(dest)
    if SETTINGS_FILE not in files:
        raise BaselineUnreadableError(f"The template at {ref} renders no {SETTINGS_FILE}.")
    schema_text = session.client.get_file_at(template, _SCHEMA_PATH, ref)
    settings = _checked_settings(yaml.safe_load(files[SETTINGS_FILE]), schema_text, SETTINGS_FILE)
    return Baseline(
        ref=ref,
        answers=answers,
        files=files,
        settings=settings,
        schema_text=schema_text,
    )


__all__ = [
    "ANSWERS_FILE",
    "LABELS_FILE",
    "RELEASE_PLEASE_CONFIG",
    "SETTINGS_FILE",
    "AnswerFlagError",
    "Baseline",
    "BaselineUnreadableError",
    "answer_sources",
    "check_answer_flags",
    "derive_answers",
    "labels_from_yaml",
    "read_answers",
    "read_repository_settings",
    "render_answers",
    "render_baseline",
    "resolve_ref",
]
