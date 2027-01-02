"""Who must approve a change to a file, from the merge rules of a branch and its CODEOWNERS file.

GitHub applies each rule of a branch, so the strictest one counts. A CODEOWNERS file alone only
asks its owners for a review. Their approval is necessary when a rule requires it.
"""

from __future__ import annotations

import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any, Final

import pathspec

# GitHub reads the first of these that the branch holds.
CODEOWNERS_PATHS: Final[tuple[str, ...]] = (".github/CODEOWNERS", "CODEOWNERS", "docs/CODEOWNERS")

# The gitignore forms that GitHub does not accept in CODEOWNERS. It skips such a line.
_REFUSED_PATTERN_RE: Final[re.Pattern[str]] = re.compile(r"^!|^\\#|\[")
_FIELD_BREAK_RE: Final[re.Pattern[str]] = re.compile(r"(?<!\\)\s+")
_COMMENT_RE: Final[re.Pattern[str]] = re.compile(r"(?:^|\s)#.*$")


class Approval(StrEnum):
    """Whose approval a change to a file needs before it reaches the branch."""

    DIRECT_PUSH = "direct_push"
    NOBODY = "nobody"
    ANYONE = "anyone"
    OWNER = "owner"
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class OwnerLine:
    """One line of a CODEOWNERS file: its pattern and the owners of each path that matches."""

    pattern: str
    owners: tuple[str, ...]

    def matches(self, path: str) -> bool:
        """Whether the line names `path`. As on GitHub, `docs/*` names only the files directly in
        `docs`, and `docs/` names every file below it."""
        return pathspec.PathSpec.from_lines("gitignore", [self.pattern]).match_file(path)


def parse_codeowners(text: str) -> tuple[OwnerLine, ...]:
    """The lines of a CODEOWNERS file that GitHub applies, in file order."""
    lines: list[OwnerLine] = []
    for raw in text.splitlines():
        content = _COMMENT_RE.sub("", raw).strip()
        if not content or _REFUSED_PATTERN_RE.search(content):
            continue
        pattern, *owners = _FIELD_BREAK_RE.split(content)
        lines.append(OwnerLine(pattern=pattern, owners=tuple(owners)))
    return tuple(lines)


def owners_of(path: str, lines: Sequence[OwnerLine]) -> tuple[str, ...]:
    """The owners of `path`: those of the last line that matches, which can name none."""
    for line in reversed(lines):
        if line.matches(path):
            return line.owners
    return ()


@dataclass(frozen=True)
class NamedReview:
    """A rule that requires approvals of one reviewer for the files that match its patterns."""

    patterns: tuple[str, ...]
    approvals: int

    def covers(self, path: str) -> bool:
        """Whether the patterns name `path`. They have the form of a gitignore file, `!` too."""
        named = pathspec.PathSpec.from_lines("gitignore", self.patterns).match_file(path)
        return named and self.approvals > 0


@dataclass(frozen=True)
class MergeRules:
    """What a branch requires of a change. `unread` names the rules that GitHub did not show."""

    pull_request: bool = False
    approvals: int = 0
    code_owners: bool = False
    named_reviews: tuple[NamedReview, ...] = ()
    unread: tuple[str, ...] = field(default=())

    def approval_of(self, path: str, lines: Sequence[OwnerLine]) -> Approval:
        """Whose approval a change to `path` needs. A rule that GitHub did not show can only be
        stricter, so the answer is unknown where the known rules ask for no approval."""
        if any(review.covers(path) for review in self.named_reviews):
            return Approval.OWNER
        if self.code_owners and owners_of(path, lines):
            return Approval.OWNER
        if self.approvals > 0:
            return Approval.ANYONE
        if self.unread:
            return Approval.UNKNOWN
        return Approval.NOBODY if self.pull_request else Approval.DIRECT_PUSH


def _named_reviews(parameters: Mapping[str, Any]) -> tuple[NamedReview, ...]:
    return tuple(
        NamedReview(
            patterns=tuple(entry.get("file_patterns") or ()),
            approvals=int(entry.get("minimum_approvals") or 0),
        )
        for entry in parameters.get("required_reviewers") or ()
    )


def rules_from_rulesets(rules: Sequence[Mapping[str, Any]]) -> MergeRules:
    """The strictest of the `pull_request` rules that GitHub lists for a branch."""
    found = [rule.get("parameters") or {} for rule in rules if rule.get("type") == "pull_request"]
    return MergeRules(
        pull_request=bool(found),
        approvals=max(
            (int(p.get("required_approving_review_count") or 0) for p in found), default=0
        ),
        code_owners=any(bool(p.get("require_code_owner_review")) for p in found),
        named_reviews=tuple(review for p in found for review in _named_reviews(p)),
    )


def rules_from_protection(protection: Mapping[str, Any]) -> MergeRules:
    """What the classic protection of a branch requires, from its full settings."""
    reviews = protection.get("required_pull_request_reviews")
    if not isinstance(reviews, Mapping):
        return MergeRules()
    return MergeRules(
        pull_request=True,
        approvals=int(reviews.get("required_approving_review_count") or 0),
        code_owners=bool(reviews.get("require_code_owner_reviews")),
    )


def strictest(first: MergeRules, second: MergeRules) -> MergeRules:
    """Both sets of rules together, as GitHub applies them."""
    return MergeRules(
        pull_request=first.pull_request or second.pull_request,
        approvals=max(first.approvals, second.approvals),
        code_owners=first.code_owners or second.code_owners,
        named_reviews=first.named_reviews + second.named_reviews,
        unread=first.unread + second.unread,
    )
