"""The names of the phases of a phased roadmap step (#6601). A command imports this module at its
start, so it imports nothing more."""

from __future__ import annotations

from enum import StrEnum


class RunPhase(StrEnum):
    """The phase that `--phase` runs: one of the three, or `all`, the three in one process."""

    PREPARE = "prepare"
    AGENT = "agent"
    PUBLISH = "publish"
    ALL = "all"


class StagePhase(StrEnum):
    """The phase that `--phase` of `devops roadmap stage`, of `devops roadmap step docs-audit`, of
    `devops roadmap step infra-plan` and of `devops roadmap step infra-apply` runs, with no `all`
    (#8540). The stage Job has no one-process run, and the other three run in one process only with
    no `--phase` (#9270, #9286)."""

    PREPARE = "prepare"
    AGENT = "agent"
    PUBLISH = "publish"


__all__ = ["RunPhase", "StagePhase"]
