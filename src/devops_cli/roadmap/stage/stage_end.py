"""End states for the stage Job agent phase (#6705, #7269)."""

from __future__ import annotations

from enum import StrEnum


class StageEnd(StrEnum):
    """How the agent phase ended (#6705): it `ended` the run, the run `unverified` its checks
    (`CompletionUnverifiedEvent`), the time budget ended (`timeout`), a model call failed
    (`provider`), the provider key reached its spend limit (`spend_limit`), another error of
    the phase stopped it (`ci_infra`), or a fault of the checkout or of its tools stopped it
    before the first model request (`setup`). `publish` trusts none of them as it is."""

    ENDED = "ended"
    UNVERIFIED = "unverified"
    TIMEOUT = "timeout"
    PROVIDER = "provider"
    SPEND_LIMIT = "spend_limit"
    CI_INFRA = "ci_infra"
    SETUP = "setup"
