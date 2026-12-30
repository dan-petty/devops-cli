"""The checks of the text of a plan of the stage Job (#10317, #10318, #10319, #10321).

`openspec validate` judges the form of a change, not what it says. `publish` reads the text of the
plan files with these checks, and the agent phase gives its agent the findings of the ones that need
no request (`text_findings`, #12176). Each reads an explicit statement and guesses nothing from prose:

- The line `Premise verdict: false` of the Feasibility section returns the item with that line, and
  opens no pull request.
- A dependency claim or a tracker claim names an issue or a pull request, which is read from GitHub
  once. Work that did not merge needs a statement that it is closed, and a closed issue tracks no
  work. Another citation is history, and it is not read.
- A plan that parses the output of an outside tool names its sample in a `Sample source:` line.
- A plan of an alert issue names the cause that it fixes in a `Cause:` line.

`prepare` reads the merged changes that name the alert of the issue (`alert_facts`), the firing
state of the alert at Alertmanager (`alert_firing`) and the alerting rules named like the alert with
the series of their expressions at Prometheus (`alert_prometheus`, #12054).
"""

from __future__ import annotations

import math
import re
import shlex
from collections.abc import Callable, Iterator, Mapping
from datetime import UTC, datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import TYPE_CHECKING, Any, Final

from pydantic import AwareDatetime, BaseModel, ConfigDict

from devops_cli.config.constants import (
    CONST_DEFECT_TITLE_PATTERN,
    CONST_ROADMAP_INCIDENT_ALERTMANAGER_TIMEOUT_SECONDS,
    CONST_ROADMAP_STAGE_ALERT_MAX_CHANGES,
    CONST_ROADMAP_STAGE_ALERT_RANGE_DAYS,
    CONST_ROADMAP_STAGE_ALERT_RANGE_STEP,
    CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS,
    CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES,
    CONST_ROADMAP_STAGE_PROMETHEUS_TIMEOUT_SECONDS,
    CONST_ROADMAP_STAGE_REFUSED_PROBLEM_MAX_CHARS,
)
from devops_cli.exceptions.config import ConfigurationError
from devops_cli.exceptions.git import GitHubNotFoundError
from devops_cli.exceptions.http import ServiceRequestError
from devops_cli.http.egress import EgressLevel
from devops_cli.lang import MESSAGES
from devops_cli.models.prometheus import PrometheusQueryResult, PrometheusSeries
from devops_cli.prometheus.client import PrometheusClient, PrometheusContentTypeError
from devops_cli.prometheus.promql import selectors
from devops_cli.roadmap.clone_git import git
from devops_cli.roadmap.incident import (
    INCIDENT_BODY_HEADING,
    fetch_alertmanager_alerts,
    require_watchdog,
)
from devops_cli.roadmap.markdown import commonmark_parser
from devops_cli.roadmap.stage.stage_change import safe_text
from devops_cli.roadmap.stage.stage_github_snapshot import referenced_issue_numbers
from devops_cli.roadmap.step_files import section_text
from devops_cli.security.sanitizer import find_secret, mask_secrets

if TYPE_CHECKING:
    from devops_cli.github.client import GitHubClient, IssueView

_PLAN_TEXT_FILES: Final[tuple[str, ...]] = ("proposal.md", "design.md", "tasks.md")
_GIT_OPERATION: Final[str] = "roadmap.stage.alert"
_ALERTMANAGER_URL_SETTING: Final[str] = "roadmap.incident.alertmanager_url"
_PROMETHEUS_URL_SETTING: Final[str] = "prometheus.url"
_PROMETHEUS_SERVICE: Final[str] = "Prometheus"

# The start of a line: a list marker, a quote or an emphasis before its first word.
_LEAD: Final[str] = r"^[\s>*_-]*"
# The verdict line of the Feasibility section, with its value. The text is that of a paragraph or a
# list item, so it has no list marker.
_VERDICT: Final[re.Pattern[str]] = re.compile(
    r"^[*_]*Premise verdict[*_]*\s*:[*_`\s]*(?P<value>[a-z]*)", re.IGNORECASE
)
_VERDICT_VALUES: Final[frozenset[str]] = frozenset({"holds", "false"})

# A claim of an item: the plan depends on it, or names it as a tracker. Work that did not happen
# breaks such a claim. Each takes a list of numbers, such as `depends on #1 and pull request #2`.
_NOUN: Final[str] = (
    r"(?:(?:the\s+)?(?:(?:merged|open|closed)\s+)?(?:plan\s+)?"
    r"(?:(?:pull request|PR|issue|change|item)s?\s+)?)"
)
_LIST: Final[str] = rf"{_NOUN}#\d+(?:\s*(?:,\s*and\b|,|and\b|&)\s*{_NOUN}#\d+)*"
_CLAIM: Final[re.Pattern[str]] = re.compile(
    rf"\b(?:(?:depends?\s+(?:on|upon)|builds?\s+(?:up)?on|blocked\s+(?:by|on)|waits?\s+(?:for|on)"
    rf"|assumes\s+(?:that\s+)?(?:the\s+)?(?:build|merge)\s+of|tracker(?:\s+issue)?(?:\s+is|:)?)"
    rf"[*_]*:?[*_\s]*(?P<list>{_LIST})|after\s+(?P<after>#\d+)\s+(?:merges|lands)\b)",
    re.IGNORECASE,
)
# A claim that an item tracks work that is still to do. A completed issue also breaks it.
_TRACKS: Final[re.Pattern[str]] = re.compile(
    rf"\b(?:tracked\s+(?:in|by)|cause\s+tracker\s+is|open\s+tracker)[*_\s]*(?P<list>{_LIST})"
    rf"|(?P<subject>#\d+)\s+(?:tracks|is\s+the\s+open\s+tracker)\b",
    re.IGNORECASE,
)
# The words before a claim that unsay it, and a line of a Dependencies section that claims nothing.
_NEGATION: Final[re.Pattern[str]] = re.compile(
    r"(?:\b(?:not|never|no longer|previously)\b|n't)\s+(?:\w+\s+){0,2}$"
    r"|\bnothing\b(?:\s+\w+){0,4}\s+$",
    re.IGNORECASE,
)
_NOT_CLAIMED: Final[re.Pattern[str]] = re.compile(
    r"\bnot (?:wait|depend|blocked)|\bpreviously blocked\b"
    r"|\bnothing\b(?:\s+\w+){0,4}\s+(?:depends|waits|is blocked)\b",
    re.IGNORECASE,
)
# The heading of the section where each number is a dependency.
_DEPENDENCIES: Final[frozenset[str]] = frozenset({"dependencies"})
# The first line of a section that lists no dependency. What follows it is background.
_NO_DEPENDENCY: Final[re.Pattern[str]] = re.compile(
    r"^[*_]*(?:None|No dependenc(?:y|ies))\b[*_]*\s*(?:[.,:;(\u2013\u2014-]|$)", re.IGNORECASE
)

# The reasons of a closed issue that say that its work did not happen.
_NOT_DONE: Final[frozenset[str]] = frozenset({"not_planned", "duplicate"})
# The words that say that a cited item is closed: for work that did not merge, and for a closed
# issue that the plan says tracks work. `not closed` says the opposite.
_DEAD_WORDS: Final[re.Pattern[str]] = re.compile(
    r"(?<!not )(?<!n't )\bclosed\b|\bunmerged\b|\bnot planned\b|\bsuperseded\b|\babandoned\b"
    r"|\bduplicate\b|\b(?:not|never)\s+(?:been\s+)?merged\b",
    re.IGNORECASE,
)
_DONE_WORDS: Final[re.Pattern[str]] = re.compile(
    r"(?<!not )(?<!n't )\b(?:closed|completed|merged)\b", re.IGNORECASE
)
_CLAUSE_END: Final[re.Pattern[str]] = re.compile(r"(?<=[.!?;])\s+")
# A quoted or a code span says what another text says, not what the plan claims.
_QUOTED: Final[re.Pattern[str]] = re.compile(r'`[^`\n]*`|"[^"\n]*"|\u201c[^\u201d\n]*\u201d')
_MARKDOWN_LINK: Final[re.Pattern[str]] = re.compile(r"\[([^\]\n]*)\]\((https?://[^)\s]*)\)")
_ITEM_URL: Final[re.Pattern[str]] = re.compile(
    r"https?://github\.com/(?P<repo>[\w.-]+/[\w.-]+)/(?:issues|pull|discussions)/(?P<number>\d+)"
)
# The numbers of another repository: `owner/name#1`, `name#1`, and the list that follows it.
_FOREIGN: Final[re.Pattern[str]] = re.compile(
    r"(?<![\w.-])(?P<prefix>[A-Za-z][\w.-]*(?:/[\w.-]+)?)#\d+(?:[\s,(]*(?:(?:and|or|&)\s+)?#\d+)*"
)

# A command that asks a tool for machine output, the programs whose output the project owns, and
# the words of a line that says that the code reads that output.
_MACHINE_OUTPUT: Final[re.Pattern[str]] = re.compile(
    r"(?:--format|--output|--output-format|\s-o)[ =](?:stream-)?jsonl?\b"
)
_CODE_SPAN: Final[re.Pattern[str]] = re.compile(r"`([^`\n]+)`")
_OWN_PROGRAMS: Final[frozenset[str]] = frozenset({"devops", "openspec"})
_RUNNERS: Final[frozenset[str]] = frozenset({"$", "uv", "run"})
# The headings of the sections that say what the plan does not build.
_NOT_BUILT: Final[frozenset[str]] = frozenset(
    {
        "existing tool considered",
        "rejected alternatives",
        "alternatives considered",
        "alternatives rejected",
    }
)
# The characters of the operators of a shell: a word with no other character is an operator.
_OPERATOR: Final[frozenset[str]] = frozenset("();<>|&")
_PARSES: Final[re.Pattern[str]] = re.compile(r"\b(?:pars|decod)\w*", re.IGNORECASE)
# The lines of a plan that run a command and do not say what the code reads.
_COMMAND_LINE: Final[re.Pattern[str]] = re.compile(
    rf"{_LEAD}(?:Verification|Pending an? \w+)\b", re.IGNORECASE
)
_SAMPLE_SOURCE: Final[re.Pattern[str]] = re.compile(
    rf"{_LEAD}Sample source\b[^:\n]*:[*_]*\s*(\S.*)$", re.IGNORECASE | re.MULTILINE
)
_LINK: Final[re.Pattern[str]] = re.compile(r"https?://[^\s)`>]+")

# The label `alertname` of an incident issue, and the marker that the incident row writes.
_INCIDENT_MARKER: Final[str] = "<!-- devops-incident-class"
_ALERT_NAME: Final[re.Pattern[str]] = re.compile(r"'alertname':\s*'([A-Za-z_]\w*)'")
# Words that name no cause. `unknown`, `none` and `n/a` count only when the cause ends there:
# `unknown field` can be a cause.
_NO_CAUSE: Final[str] = (
    r"(?:(?:unknown|none|n/a)(?:[ \t]+yet)?(?=[*_`]*[ \t]*(?:$|[.,;:(\u2013\u2014]|-\s))"
    r"|(?:tbd|to be determined|not (?:yet )?(?:known|found|determined))\b|\?)"
)
_CAUSE: Final[re.Pattern[str]] = re.compile(
    rf"{_LEAD}Cause\b[*_]*[ \t]*:[*_` \t]*+(?!{_NO_CAUSE})\S",
    re.IGNORECASE | re.MULTILINE,
)


class PrometheusRuleFacts(BaseModel):
    """The expression of one alerting rule named like the alert, the text of the series that
    `prepare` read for it, and whether the replies held a series (#12054). `text` can be empty
    when the replies held series that the limits removed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    expression: str
    text: str
    had_series: bool = False


class PrometheusFacts(BaseModel):
    """What `prepare` read of the alert at Prometheus (#12054): one entry for each alerting rule
    named like the alert, and whether the text of the series reached a limit."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    rules: tuple[PrometheusRuleFacts, ...] = ()
    truncated: bool = False


class AlertFacts(BaseModel):
    """What `prepare` knows of the alert of an incident issue: its name, the time the issue was
    filed, the merged changes of the default branch that name it since then, whether Alertmanager
    reports the alert as firing, and what Prometheus holds of its rule (#10319, #12054)."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    filed: AwareDatetime | None = None
    changes: tuple[str, ...] = ()
    firing: bool
    prometheus: PrometheusFacts | None = None


def alert_name(body: str) -> str | None:
    """The alert of the incident issue whose text is `body`, or None for another issue."""
    if _INCIDENT_MARKER not in body:
        return None
    found = _ALERT_NAME.search(body)
    return found.group(1) if found else None


def alert_firing(alertmanager_url: str | None, name: str) -> bool:
    """Whether Alertmanager lists an alert named `name` (#10319). A silenced or inhibited alert
    fires too: a silence hides the signal and leaves the cause. An alert that is not in the list is
    quiet only when the list holds `Watchdog`. A failed request or a list without it raises
    `ServiceRequestError`, and an unset `alertmanager_url` raises `ConfigurationError` naming the
    setting."""
    if not alertmanager_url:
        raise ConfigurationError(
            f"Set {_ALERTMANAGER_URL_SETTING}: the stage job reads the firing state of an alert "
            "issue from Alertmanager.",
            key=_ALERTMANAGER_URL_SETTING,
        )
    alerts = fetch_alertmanager_alerts(
        alertmanager_url, timeout=CONST_ROADMAP_INCIDENT_ALERTMANAGER_TIMEOUT_SECONDS
    )
    if any(_alertname_of(alert) == name for alert in alerts):
        return True
    require_watchdog(alerts)
    return False


def _alertname_of(alert: Mapping[str, Any]) -> str | None:
    """The label `alertname` of an Alertmanager alert, or None when it holds none."""
    labels = alert.get("labels")
    if not isinstance(labels, Mapping):
        return None
    found = labels.get("alertname")
    return found if isinstance(found, str) else None


def alert_facts(
    client: GitHubClient,
    clone: Path,
    sha: str,
    *,
    repo: str,
    number: int,
    name: str,
    firing: bool,
) -> AlertFacts:
    """The facts of alert `name` of item `number`: the filing time from GitHub, and each commit of
    `sha` since then whose message names the alert, as a whole word. A squash commit takes the body of its pull
    request, so these are the merged pull requests that name it. `firing` is the live state of the
    alert at Alertmanager."""
    filed = client.get_issue(repo, number).created_at
    since = [] if filed is None else [f"--since={filed.isoformat()}"]
    listed = git(
        clone,
        "log",
        sha,
        *since,
        "--extended-regexp",
        f"--grep=(^|[^A-Za-z0-9_]){name}([^A-Za-z0-9_]|$)",
        f"--max-count={CONST_ROADMAP_STAGE_ALERT_MAX_CHANGES}",
        "--format=%h %as %s",
        operation=_GIT_OPERATION,
    )
    return AlertFacts(name=name, filed=filed, changes=tuple(listed.splitlines()), firing=firing)


def alert_prometheus(prometheus_url: str | None, name: str, *, now: datetime) -> PrometheusFacts:
    """The alerting rules named `name` at Prometheus, with the instant result of each of their
    expressions and the 7-day range of the expression where it selects a series (#12054). An unset
    `prometheus_url` raises `ConfigurationError` naming the setting. A failed request, a reply that
    is not JSON and a reply whose status is not `success` raise `DevOpsCLIError`."""
    if not prometheus_url:
        raise ConfigurationError(
            f"Set {_PROMETHEUS_URL_SETTING}: the stage job reads the alerting rule and the series "
            "of an alert issue from Prometheus.",
            key=_PROMETHEUS_URL_SETTING,
        )
    try:
        with PrometheusClient(
            prometheus_url,
            EgressLevel.PRIVATE,
            timeout=CONST_ROADMAP_STAGE_PROMETHEUS_TIMEOUT_SECONDS,
        ) as client:
            reply = client.rules()
            _require_success(reply, "the rules read")
            return _prometheus_facts(client, _alerting_expressions(reply, name), now=now)
    except PrometheusContentTypeError as exc:
        raise ConfigurationError(f"{_PROMETHEUS_URL_SETTING}: {exc}") from exc


def _prometheus_facts(
    client: PrometheusClient, expressions: tuple[str, ...], *, now: datetime
) -> PrometheusFacts:
    """The series of each of `expressions`: the instant result and, where the expression selects a
    series, the 7-day range. The series limit and the character limit apply to the total of each of
    them, and the text passes through `mask_secrets` before the cut."""
    rules: list[PrometheusRuleFacts] = []
    series_left = CONST_ROADMAP_STAGE_PROMETHEUS_MAX_SERIES
    chars_left = CONST_ROADMAP_STAGE_PROMETHEUS_MAX_CHARS
    truncated = False
    for expression in expressions:
        instant = _result(client.query(expression), "the instant read", ranged=False)
        ranged = (
            _result(
                client.query_range(expression, **_range_window(now)), "the range read", ranged=True
            )
            if selectors(expression)
            else PrometheusQueryResult(status="success")
        )
        lines, more = _series_lines(instant, ranged, limit=series_left)
        text = mask_secrets("\n".join(lines))
        series_left -= len(lines)
        truncated = truncated or more
        if len(text) > chars_left:
            text = text[:chars_left]
            truncated = True
        chars_left -= len(text)
        rules.append(
            PrometheusRuleFacts(
                expression=expression,
                text=text,
                had_series=bool(instant.series or ranged.series),
            )
        )
    return PrometheusFacts(rules=tuple(rules), truncated=truncated)


def _range_window(now: datetime) -> dict[str, str]:
    """The start, the end and the step of the 7-day range read of an alert expression (#12054)."""
    end = now.astimezone(UTC)
    start = end - timedelta(days=CONST_ROADMAP_STAGE_ALERT_RANGE_DAYS)
    return {
        "start": start.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "end": end.strftime("%Y-%m-%dT%H:%M:%SZ"),
        "step": CONST_ROADMAP_STAGE_ALERT_RANGE_STEP,
    }


def _require_success(reply: Mapping[str, Any], read: str) -> None:
    """Raise `ServiceRequestError` unless `reply` of the Prometheus `read` has the status
    `success`."""
    if reply.get("status") == "success":
        return
    error = str(reply.get("error") or "no error text")
    raise ServiceRequestError(
        f"{_PROMETHEUS_SERVICE}: {read} gave the status {reply.get('status')!r}: {error}. Check "
        f"{_PROMETHEUS_URL_SETTING} and the {_PROMETHEUS_SERVICE} server.",
        service=_PROMETHEUS_SERVICE,
        status_code=None,
        attempts=1,
        seconds=0.0,
    )


def _result(reply: dict[str, Any], read: str, *, ranged: bool) -> PrometheusQueryResult:
    """`reply` of the Prometheus `read` as a query result."""
    _require_success(reply, read)
    parse = (
        PrometheusQueryResult.from_range_response
        if ranged
        else PrometheusQueryResult.from_instant_response
    )
    return parse(reply)


def _alerting_expressions(reply: Mapping[str, Any], name: str) -> tuple[str, ...]:
    """Each `query` of the alerting rules named `name` in a Prometheus rules reply. A recording
    rule of that name is no alert rule, and two alerting rules can hold one name."""
    data = reply.get("data")
    groups = data.get("groups") if isinstance(data, Mapping) else None
    found: list[str] = []
    for group in groups if isinstance(groups, list) else []:
        rules = group.get("rules") if isinstance(group, Mapping) else None
        for rule in rules if isinstance(rules, list) else []:
            if not isinstance(rule, Mapping):
                continue
            if rule.get("type") != "alerting" or rule.get("name") != name:
                continue
            query = rule.get("query")
            if isinstance(query, str) and query:
                found.append(query)
    return tuple(found)


def _series_lines(
    instant: PrometheusQueryResult, ranged: PrometheusQueryResult, *, limit: int
) -> tuple[list[str], bool]:
    """One line for each series of `instant`, and then one line for each series that only `ranged`
    holds, at most `limit` lines (#12054). Gives the lines and whether a series stayed out. A series
    of the range reply that the instant reply holds shows its value now. Another series of the range
    reply shows `value=none now`: the expression gave it only while its condition was true."""
    bounds = {_series_key(series.labels): _extremes(series) for series in ranged.series}
    lines: list[str] = []
    held: set[tuple[tuple[str, str], ...]] = set()
    more = False
    for series in instant.series:
        key = _series_key(series.labels)
        held.add(key)
        if len(lines) >= limit:
            more = True
            continue
        line = f"{_label_set(series.labels)} value={series.value}"
        if (found := bounds.get(key)) is not None:
            line = f"{line} {found}"
        lines.append(line)
    for series in ranged.series:
        key = _series_key(series.labels)
        if key in held:
            continue
        held.add(key)
        if len(lines) >= limit:
            more = True
            continue
        line = f"{_label_set(series.labels)} value=none now"
        if (found := _extremes(series)) is not None:
            line = f"{line} {found}"
        lines.append(line)
    return lines, more


def _label_set(labels: Mapping[str, str]) -> str:
    """The label set of a series as `name="value"` pairs in the order of their names, without
    `__name__`. An empty label set is `{}`."""
    pairs = ", ".join(
        f'{key}="{value}"' for key, value in sorted(labels.items()) if key != "__name__"
    )
    return pairs or "{}"


def _series_key(labels: Mapping[str, str]) -> tuple[tuple[str, str], ...]:
    """The whole label set of a series, as the key that matches an instant series to a range
    series."""
    return tuple(sorted(labels.items()))


def _extremes(series: PrometheusSeries) -> str | None:
    """The `max=` and `min=` columns of a range series, with the sample text of the largest and of
    the smallest finite sample as Prometheus gave it. None when the series holds no finite
    sample."""
    samples: list[tuple[float, str]] = []
    for _, text in series.values:
        try:
            number = float(text)
        except ValueError:
            continue
        if math.isfinite(number):
            samples.append((number, text))
    if not samples:
        return None
    largest = max(samples, key=lambda sample: sample[0])
    smallest = min(samples, key=lambda sample: sample[0])
    return f"max={largest[1]} min={smallest[1]}"


def is_incident_body(body: str) -> bool:
    """Whether `body` is the text that the incident job writes, and not a text that quotes it."""
    return body.lstrip().startswith(INCIDENT_BODY_HEADING)


def merged_fixes(changes: tuple[str, ...]) -> tuple[str, ...]:
    """The changes of `AlertFacts.changes` whose subject has the Conventional Commit type `fix`.
    A plan, a document or a test that names the alert fixes no cause."""
    return tuple(
        change
        for change in changes
        if re.match(CONST_DEFECT_TITLE_PATTERN, change.split(" ", 2)[-1])
    )


def _plan_texts(files: Mapping[str, str]) -> dict[str, str]:
    """The text of the proposal, the design and the tasks of the change, by file name."""
    return {
        name: text
        for path, text in sorted(files.items())
        if (name := PurePosixPath(path).name) in _PLAN_TEXT_FILES
    }


def _prose(text: str) -> Iterator[str]:
    """The lines of each paragraph, list item and heading of `text`. A code block and a quote
    say what another text says, so they give no line."""
    quoted = 0
    for token in commonmark_parser().parse(text):
        if token.type == "blockquote_open":
            quoted += 1
        elif token.type == "blockquote_close":
            quoted -= 1
        elif token.type == "inline" and not quoted:
            yield from token.content.splitlines()


def _verdicts(files: Mapping[str, str]) -> list[tuple[str, str]]:
    """Each verdict line of the Feasibility section of the proposal, with its value."""
    proposal = _plan_texts(files).get("proposal.md", "")
    lines = _prose(section_text(proposal, frozenset({"feasibility"})))
    return [
        (line.strip(), found["value"].casefold())
        for line in lines
        if (found := _VERDICT.match(line))
    ]


def false_premise(files: Mapping[str, str]) -> tuple[str, ...]:
    """The verdict lines that find the premise false, masked, each safe for a comment. Empty when
    the plan writes no such line: nothing else returns an item."""
    found = (safe_text(mask_secrets(line)) for line, value in _verdicts(files) if value == "false")
    return tuple(line[:CONST_ROADMAP_STAGE_REFUSED_PROBLEM_MAX_CHARS] for line in found)


def verdict_findings(files: Mapping[str, str]) -> list[str]:
    """The finding of a proposal with no verdict line, or with a line that has another value."""
    values = {value for _, value in _verdicts(files)}
    if values and values <= _VERDICT_VALUES:
        return []
    return [MESSAGES.roadmap.stage_plan_no_verdict]


def _own_links(line: str, repo: str) -> str:
    """`line` with each link to an issue or a pull request of `repo` as its number. A link to one
    of another repository becomes a number of that repository, which is not read."""

    def number(found: re.Match[str]) -> str:
        own = found["repo"].casefold() == repo.casefold()
        return f"#{found['number']}" if own else f"{found['repo']}#{found['number']}"

    def link(found: re.Match[str]) -> str:
        item = _ITEM_URL.match(found[2])
        return number(item) if item else found[1]

    return _ITEM_URL.sub(number, _MARKDOWN_LINK.sub(link, line))


def _without_others(line: str, repo: str) -> str:
    """The claims of `line`: no quoted span, no code span, and no number of another repository."""
    own = {repo.casefold(), repo.rsplit("/", 1)[-1].casefold(), "pr", "issue"}
    return _FOREIGN.sub(
        lambda found: found[0] if found["prefix"].casefold() in own else "",
        _QUOTED.sub("", line),
    )


def _claimed(clause: str, pattern: re.Pattern[str]) -> Iterator[int]:
    """The numbers that a claim of `pattern` in `clause` names. A negated claim names none."""
    for found in pattern.finditer(clause):
        if _NEGATION.search(clause[: found.start()]):
            continue
        named = next(group for group in found.groups() if group)
        yield from referenced_issue_numbers(named)


def _clauses(text: str, repo: str, *, claims: bool = False) -> list[str]:
    """The clauses of the prose of `text`, with each own link as its number. With `claims`, a line
    loses what claims nothing before its split, so a span that holds a clause end stays whole."""
    lines = (_own_links(line, repo) for line in _prose(text))
    if claims:
        lines = (_without_others(line, repo) for line in lines)
    return [clause for line in lines for clause in _CLAUSE_END.split(line) if clause]


def _claims(files: Mapping[str, str], repo: str) -> tuple[set[int], set[int]]:
    """The numbers that the plan claims, and those that it says track work."""
    claimed: set[int] = set()
    tracking: set[int] = set()
    for text in _plan_texts(files).values():
        for clause in _clauses(text, repo, claims=True):
            claimed.update(_claimed(clause, _CLAIM))
            tracking.update(_claimed(clause, _TRACKS))
        section = _clauses(section_text(text, _DEPENDENCIES), repo, claims=True)[1:]
        if section and _NO_DEPENDENCY.match(section[0]):
            continue
        for clause in section:
            if not _NOT_CLAIMED.search(clause):
                claimed.update(referenced_issue_numbers(clause))
    return claimed, tracking


def _says(clauses: list[str], number: int, words: re.Pattern[str]) -> bool:
    """Whether a clause that names `#<number>` says one of `words`."""
    named = re.compile(rf"(?<![\w/#])#{number}\b")
    return any(named.search(clause) and words.search(clause) for clause in clauses)


def _citation_finding(clauses: list[str], found: IssueView, *, tracks: bool) -> str | None:
    """The finding of the claim of `found` in a plan of `clauses`, or None."""
    if found.state != "closed":
        return None
    number = found.number
    unmerged = found.is_pull_request and found.merged_at is None
    if unmerged or (not found.is_pull_request and found.state_reason in _NOT_DONE):
        if _says(clauses, number, _DEAD_WORDS):
            return None
        state = "a pull request closed with no merge" if unmerged else "closed as not done"
        return MESSAGES.roadmap.stage_plan_cites_dead.format(number=number, state=state)
    if tracks and not found.is_pull_request and not _says(clauses, number, _DONE_WORDS):
        return MESSAGES.roadmap.stage_plan_cites_closed_tracker.format(number=number)
    return None


def citation_findings(
    files: Mapping[str, str], *, repo: str, item: int, read: Callable[[int], IssueView]
) -> list[str]:
    """The findings of the issues and pull requests of `repo` that the plan of item `item` claims,
    with one `read` for each number. A number that names nothing gives no finding. A failed read
    raises as `read` does."""
    claimed, tracking = _claims(files, repo)
    clauses = [c for text in _plan_texts(files).values() for c in _clauses(text, repo)]
    findings: list[str] = []
    for number in sorted((claimed | tracking) - {item}):
        try:
            found = read(number)
        except GitHubNotFoundError:
            continue
        if finding := _citation_finding(clauses, found, tracks=number in tracking):
            findings.append(finding)
    return findings


def _program(command: str) -> str:
    """The program that `command` runs, past `$`, `uv run` and the variables before it."""
    for word in _split(command):
        if word not in _RUNNERS and "=" not in word:
            return word
    return ""


def _is_outside(command: str) -> bool:
    """Whether `command` asks a tool that the project does not own for machine output. A span
    that starts with an option names no tool."""
    program = _program(command)
    named = bool(program) and not program.startswith("-") and program not in _OWN_PROGRAMS
    return named and _MACHINE_OUTPUT.search(command) is not None


def _parsed_command(text: str) -> str | None:
    """The first command of an outside tool in `text` whose output the same paragraph says that
    the code reads, on a line that is no verification and no step after the merge."""
    commands = (
        str(command)
        for line in text.splitlines()
        if not _COMMAND_LINE.match(line) and _PARSES.search(line)
        for command in _CODE_SPAN.findall(line)
    )
    return next(filter(_is_outside, commands), None)


def _built(text: str) -> str:
    """`text` without the lines of its sections that say what the plan does not build."""
    rejected = set(section_text(text, _NOT_BUILT).splitlines())
    return "\n".join(line for line in text.splitlines() if line not in rejected)


def _split(command: str) -> list[str]:
    """The words of `command` as the shell reads them, or by its spaces when a quote is open."""
    try:
        return shlex.split(command)
    except ValueError:
        return command.split()


def _words(command: str) -> list[str]:
    """The words of `command`, each program path as its name."""
    return [word if word.startswith("-") else word.rsplit("/", 1)[-1] for word in _split(command)]


def _shell_words(command: str) -> list[str]:
    """The words of `command` with each operator of the shell as a word, or its words by the
    spaces when a quote is open. An operator inside a quoted text is a part of that text."""
    lexer = shlex.shlex(command, posix=True, punctuation_chars=True)
    lexer.whitespace_split = True
    lexer.commenters = ""
    try:
        return list(lexer)
    except ValueError:
        return command.split()


def _reads_test(command: str) -> bool:
    """Whether a word of `command` is a path under `tests/` that no redirect and no `tee` writes.
    A quoted text with a space is no path, so a test path inside it is not read."""
    writer = ""
    for word in _shell_words(command):
        if _OPERATOR.issuperset(word):
            writer = word if ">" in word else ""
        elif word == "tee":
            writer = word
        elif writer:
            # A redirect writes one file, and `tee` writes each file up to the next operator.
            writer = writer if writer == "tee" else ""
        elif "tests/" in word and len(word.split()) == 1:
            return True
    return False


def _is_capture(command: str, parsed: str | None) -> bool:
    """Whether `command` can capture the sample: a command of the tool that `parsed` names, or
    with no such command one with an option or a pipe. A command that reads a test of the
    repository and one of a program that the project owns capture nothing."""
    words = _words(command)
    if len(words) < 2 or _reads_test(command) or _program(command) in _OWN_PROGRAMS:
        return False
    if parsed is not None:
        return _program(parsed).rsplit("/", 1)[-1] in words
    return any(word.startswith("-") or word in {"|", ">"} for word in words)


def _is_sample(source: str, parsed: str | None, repo: str) -> bool:
    """Whether `source` gives a capture command or the link of a schema. A link into the
    repository and the link of an issue or a pull request are no schema."""
    links = (
        link
        for link in _LINK.findall(source)
        if repo.casefold() not in link.casefold() and not _ITEM_URL.match(link)
    )
    if any(links):
        return True
    return any(_is_capture(command, parsed) for command in _CODE_SPAN.findall(source))


def sample_findings(files: Mapping[str, str], *, repo: str) -> list[str]:
    """The findings of the sample of the outside output that the plan of `repo` parses (#10321)."""
    text = "\n".join(_plan_texts(files).values())
    command = _parsed_command("\n".join(map(_built, _plan_texts(files).values())))
    sources = _SAMPLE_SOURCE.findall(text)
    findings = [
        MESSAGES.roadmap.stage_plan_sample_refused.format(source=safe_text(mask_secrets(source)))
        for source in sources
        if not _is_sample(source, command, repo)
    ]
    if command is not None and not sources:
        findings.append(
            MESSAGES.roadmap.stage_plan_sample_missing.format(command=mask_secrets(command))
        )
    return findings


def cause_findings(files: Mapping[str, str], body: str) -> list[str]:
    """The finding of a plan of an alert issue, whose text is `body`, that names no cause."""
    name = alert_name(body)
    if name is None or any(_CAUSE.search(text) for text in _plan_texts(files).values()):
        return []
    return [MESSAGES.roadmap.stage_plan_no_cause.format(alert=name)]


def secret_findings(files: Mapping[str, str]) -> list[str]:
    """The finding of each file that holds text like a secret, at its first line of that kind."""
    return [
        MESSAGES.roadmap.stage_secret.format(path=path, line=found.line, label=found.label)
        for path, text in files.items()
        if (found := find_secret(text))
    ]


def text_findings(files: Mapping[str, str], *, repo: str, body: str) -> list[str]:
    """The findings of the text of the plan of `repo` for the issue text `body` that need no request:
    its secrets, its verdict line, its samples and the cause of an alert."""
    return [
        *secret_findings(files),
        *verdict_findings(files),
        *sample_findings(files, repo=repo),
        *cause_findings(files, body),
    ]


__all__ = [
    "AlertFacts",
    "PrometheusFacts",
    "PrometheusRuleFacts",
    "alert_facts",
    "alert_firing",
    "alert_name",
    "alert_prometheus",
    "cause_findings",
    "citation_findings",
    "false_premise",
    "is_incident_body",
    "merged_fixes",
    "sample_findings",
    "secret_findings",
    "text_findings",
    "verdict_findings",
]
