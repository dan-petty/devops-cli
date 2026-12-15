"""The processes in which a roadmap step that runs an agent may act (#2667, #6601).

The shell of an agent is no security boundary: the pod of a runner Job is the sandbox. So a step
runs only in a runner Job, with a token of the App for one repository, and the agent phase holds
no GitHub credential.
"""

from __future__ import annotations

import os

from devops_cli.config.constants import CONST_GITHUB_AGENT_REFUSED_ENV
from devops_cli.config.settings import load_settings
from devops_cli.core.process import acts_as_github_app
from devops_cli.exceptions import RoadmapImplementError
from devops_cli.lang import MESSAGES
from devops_cli.valkey.cache import install_shared_cache_tier


def require_runner(repo: str) -> None:
    """Raise `RoadmapImplementError` unless the process is a runner Job for `repo`:
    `roadmap.implement.in_runner` is true, the process acts as the GitHub App, and its token is
    limited to `repo` by `service.github_app.token_repository`. A Job that `devops k8s run-job`
    makes sets no such repository, and its token would cover the whole installation (#2667). The
    job calls this before it reads a repository or asks a model."""
    settings = load_settings()
    texts = MESSAGES.roadmap
    if not settings.roadmap.implement.in_runner:
        raise RoadmapImplementError(texts.implement_job_runner_refused)
    if not acts_as_github_app():
        raise RoadmapImplementError(texts.implement_job_token_not_app)
    scoped = settings.service.github_app.token_repository
    if (scoped or "").casefold() != repo.casefold():
        raise RoadmapImplementError(
            texts.implement_job_token_scope_refused.format(repo=repo, scoped=scoped or "unset")
        )


def require_agent_no_github_credentials(
    *, error_cls: type[Exception] = RoadmapImplementError
) -> None:
    """Raise `error_cls` if any GitHub App private key or token variable is present in the
    environment, and disable the shared Valkey cache tier for this agent process (#2695, #5506,
    #6601, #10058, ADR 0061)."""
    held = [name for name in CONST_GITHUB_AGENT_REFUSED_ENV if os.environ.get(name, "").strip()]
    if held:
        raise error_cls(
            MESSAGES.roadmap.implement_agent_phase_key_refused.format(names=", ".join(sorted(held)))
        )
    install_shared_cache_tier(None)


def require_agent_runner() -> None:
    """Raise `RoadmapImplementError` unless the process is the agent phase of a runner Job: the
    agent phase holds the model key only, so `roadmap.implement.in_runner` is true and the
    environment holds no App private key and no GitHub token (#2695, #6601)."""
    texts = MESSAGES.roadmap
    if not load_settings().roadmap.implement.in_runner:
        raise RoadmapImplementError(texts.implement_job_runner_refused)
    require_agent_no_github_credentials(error_cls=RoadmapImplementError)


__all__ = ["require_agent_no_github_credentials", "require_agent_runner", "require_runner"]
