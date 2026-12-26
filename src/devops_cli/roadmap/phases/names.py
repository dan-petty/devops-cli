"""The names of the phases of a phased roadmap step (#6601). A command imports this module at its
start, so it imports nothing more."""

from __future__ import annotations

from enum import StrEnum


class RunPhase(StrEnum):
    """The phase that `--phase` runs: `prepare`, `agent` or `publish` (#8540)."""

    PREPARE = "prepare"
    AGENT = "agent"
    PUBLISH = "publish"


class StagePhase(StrEnum):
    """The phase that `--phase` of `devops roadmap stage`, of `devops roadmap step docs-audit`, of
    `devops roadmap step infra-plan` and of `devops roadmap step infra-apply` runs, with no `all`
    (#8540). The stage Job has no one-process run, and the other three run in one process only with
    no `--phase` (#9270, #9286)."""

    PREPARE = "prepare"
    AGENT = "agent"
    PUBLISH = "publish"


class RefinePhase(StrEnum):
    """The phase that `--phase` of `devops roadmap refine` runs, in this order (#10265). `agent`
    and `judge` hold the model key and no GitHub credential, and the other three hold the App key.
    `read` is between the two model phases, because the reads of GitHub that the review needs
    depend on the proposal."""

    PREPARE = "prepare"
    AGENT = "agent"
    READ = "read"
    JUDGE = "judge"
    PUBLISH = "publish"


__all__ = ["RefinePhase", "RunPhase", "StagePhase"]
