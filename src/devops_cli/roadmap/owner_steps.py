"""Owner-only step classes and deterministic patterns (`AGENTS.md:21`, #8988).

Kept free of `devops_cli.roadmap` imports so `resolve`, `resolve_answer`, and
`post_merge_step` can share `owner_class_of` without introducing import cycles.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

from devops_cli.config.constants import CONST_APP_NAME, CONST_PROJECT_CONFIG_FILENAME

ALLOWED_OWNER_CLASS_SOURCES: Final[frozenset[str]] = frozenset(
    {
        "AGENTS.md:11",
        "AGENTS.md:16",
        "AGENTS.md:21",
        "CONTRIBUTING.md",
        "docs/adr/0067-release-please-arms-auto-merge-without-a-poller.md",
        "docs/adr/0048-job-limits-are-settings-with-soft-caps-and-hard-ceilings.md",
    }
)


@dataclass(frozen=True)
class OwnerOnlyClass:
    """One category of question that only the repository owner can answer."""

    kind: str
    description: str
    source_path: str
    quote: str


OWNER_ONLY_CLASSES: Final[tuple[OwnerOnlyClass, ...]] = (
    OwnerOnlyClass(
        kind="merges",
        description="Merging pull requests or granting merge authority.",
        source_path="AGENTS.md:21",
        quote="**Only a person** merges a pull request outside homelab",
    ),
    OwnerOnlyClass(
        kind="secret values",
        description=(
            "Typing or reading the value of a secret that an agent would see, or replacing a "
            "credential that someone printed, pasted or committed."
        ),
        source_path="AGENTS.md:21",
        quote="sees a secret value",
    ),
    OwnerOnlyClass(
        kind="hardware",
        description="Purchasing, wiring, or provisioning physical hardware.",
        source_path="AGENTS.md:21",
        quote="works on hardware",
    ),
    OwnerOnlyClass(
        kind="config edits",
        description="Editing the devops-cli user configuration file config.yaml.",
        source_path="CONTRIBUTING.md",
        quote=(
            "Ask the owner only a question that only the owner can answer: "
            "a merge, a secret value, hardware, a release or an edit of the devops-cli user "
            "configuration file `config.yaml`."
        ),
    ),
    OwnerOnlyClass(
        kind="releases",
        description="Changing the release workflow or triggering a release.",
        source_path="docs/adr/0067-release-please-arms-auto-merge-without-a-poller.md",
        quote=(
            "Agents change the release workflow only through ordinary pull requests, "
            "and never merge releases"
        ),
    ),
    OwnerOnlyClass(
        kind="risk acceptance",
        description="Accepting a risk or security finding past the 14-day limit.",
        source_path="AGENTS.md:21",
        quote="accepts a risk past the 14-day limit",
    ),
    OwnerOnlyClass(
        kind="spend caps",
        description="Approving token, cost, or spend caps and billing limits.",
        source_path="docs/adr/0048-job-limits-are-settings-with-soft-caps-and-hard-ceilings.md",
        quote="A change of a USD ceiling is a pull request that gives the spend for each success",
    ),
    OwnerOnlyClass(
        kind="thresholds",
        description="Lowering a coverage, lint, or quality gate threshold.",
        source_path="AGENTS.md:11",
        quote="Never lower a threshold unless the owner allows it",
    ),
    OwnerOnlyClass(
        kind="private data",
        description="Handling internal hostnames, private addresses, or private data.",
        source_path="AGENTS.md:16",
        quote="Keep private data out of the repository.",
    ),
)

_USER_CONFIG_HOME_DIR: Final[str] = f".config/{CONST_APP_NAME}"
_OWNER_PATTERNS: Final[tuple[tuple[str, re.Pattern[str]], ...]] = (
    (
        "thresholds",
        re.compile(
            r"\b(?:lower|reduce|relax|drop|raise)\b.*\b(?:threshold|ratchet|coverage|gate)\b"
            r"|\b(?:branch|line|test)\s+coverage\s+threshold\b",
            re.IGNORECASE,
        ),
    ),
    (
        "merges",
        re.compile(
            r"\b(?:merge\s+(?:the\s+|this\s+)?pull\s+request|auto[- ]?merge|who\s+merges)\b",
            re.IGNORECASE,
        ),
    ),
    # A rotation that seals a value no agent sees is an agent step (SECURITY.md, Agent Steps):
    # only a value that an agent would see, or a credential that someone exposed, stays here.
    (
        "secret values",
        re.compile(
            r"\b(?:(?:secret|token|key|credential)\s+values?"
            r"|values?\s+of\s+(?:the\s+|a\s+)?(?:secret|token|credential|(?:api\s+|signing\s+)?key)"
            r"|(?:exposed|leaked|printed|pasted|committed)\s+(?:secret|token|credential|key)s?)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "hardware",
        re.compile(
            r"\b(?:hardware|physical\s+node|gpu\s+node|bare[- ]metal|machine\s+spec)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "spend caps",
        re.compile(
            r"\b(?:spend\s+cap|spend\s+limit|budget\s+cap|cost\s+limit|spending\s+limit"
            r"|(?:approv\w*|accept\w*|allow\w*|set\w*)[^.?!]*\b(?:spend|budget|cost\s+rise"
            r"|paid\s+(?:comparison\s+)?run)"
            r"|(?:model|cloud)\s+spend|paid\s+(?:comparison\s+)?run|cost\s+rise)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "private data",
        re.compile(
            r"\b(?:private\s+data|internal\s+hostname|private\s+ip|private\s+address)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "releases",
        re.compile(
            r"\b(?:release-now|cut\s+a\s+release|trigger\s+(?:a\s+)?release|release\s+workflow"
            r"|(?:create|creates|publish|publishes|cut|cuts)\s+(?:a\s+|the\s+)?(?:github\s+)?release"
            r"|push\s+(?:a\s+|the\s+)?release\s+tag"
            r"|merge\s+(?:a\s+|the\s+)?release\s+(?:pull\s+request|pr)"
            r"|gh\s+release\s+create)\b",
            re.IGNORECASE,
        ),
    ),
    (
        "risk acceptance",
        re.compile(
            r"\baccept\w*\b[^.?!]*\b14[- ]day\s+limit\b",
            re.IGNORECASE,
        ),
    ),
    (
        "config edits",
        re.compile(
            rf"\b(?:add|adds|change|changes|edit|edits|set|sets)\b[^.?!]*"
            rf"(?<![\w/\\.-])(?:(?:~/)?{re.escape(_USER_CONFIG_HOME_DIR)}/)?"
            rf"{re.escape(CONST_PROJECT_CONFIG_FILENAME)}\b"
            r"|\bdevops\s+infra\s+onboard\b[^.?!]*\s--confirm\b",
            re.IGNORECASE,
        ),
    ),
)


def owner_class_of(text: str) -> str | None:
    """The owner-only class that `text` names, or None: a step that only a person does."""
    for kind, pattern in _OWNER_PATTERNS:
        if pattern.search(text):
            return kind
    return None


__all__ = [
    "ALLOWED_OWNER_CLASS_SOURCES",
    "OWNER_ONLY_CLASSES",
    "OwnerOnlyClass",
    "owner_class_of",
]
