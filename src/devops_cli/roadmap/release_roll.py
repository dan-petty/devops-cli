"""Which release the cluster runs (#2917).

Argo CD deploys the pins that git holds: Deployment `roadmap-service` names the digest of the
Service image, and CronJob `devops-cli-runner` the digest of the runner image. A release runs when
the digests that the tags of the release name in the registry equal both of them. A newer release
holds the changes of each older one, so a newer release that runs also means that those changes
run.
"""

from __future__ import annotations

import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import datetime, timedelta

import httpx2

from devops_cli.config.constants import (
    CONST_ROADMAP_RELEASE_IMAGE_GRACE_MINUTES,
    CONST_ROADMAP_RELEASE_IMAGE_PREFIX,
    CONST_ROADMAP_SERVICE_CONTAINER,
    CONST_ROADMAP_SERVICE_DEPLOYMENT,
)
from devops_cli.config.defaults import DEFAULT_HTTP_TIMEOUT_SECONDS
from devops_cli.docker.registry import tag_digest
from devops_cli.exceptions.docker import RegistryTagNotFoundError
from devops_cli.github.repo_ref import RepoRef
from devops_cli.k8s.cluster_job import RUNNER_TEMPLATE
from devops_cli.k8s.cluster_job_api import ClusterJobs
from devops_cli.roadmap.release_feed import ReleaseInfo

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class RolledDigests:
    """The digests that the cluster runs now, None for an image that names none."""

    service: str | None
    runner: str | None


def cluster_digests(jobs: ClusterJobs) -> RolledDigests:
    """The Service digest of the Deployment and the runner digest of the CronJob. Raises
    ClusterJobError when either object cannot be read."""
    return RolledDigests(
        service=jobs.deployment_digest(
            CONST_ROADMAP_SERVICE_DEPLOYMENT, CONST_ROADMAP_SERVICE_CONTAINER
        ),
        runner=jobs.template_digest(RUNNER_TEMPLATE),
    )


def live_release(
    releases: Sequence[ReleaseInfo],
    cluster: RolledDigests,
    client: httpx2.Client,
    *,
    now: datetime,
) -> ReleaseInfo | None:
    """The first of `releases`, newest first, whose two tags name the digests of `cluster`, or
    None. It reads no tag of a release older than the one it returns. A tag that the registry does
    not hold (HTTP 404) on a release published less than `CONST_ROADMAP_RELEASE_IMAGE_GRACE_MINUTES`
    before `now` means that the build has not ended: the walk skips that release and goes on to
    the older ones (#3507). Raises RegistryTagNotFoundError for a missing tag of an older release,
    and RegistryReadError when the registry gives no digest for another reason."""
    if cluster.service is None or cluster.runner is None:
        return None
    grace = timedelta(minutes=CONST_ROADMAP_RELEASE_IMAGE_GRACE_MINUTES)
    for release in releases:
        try:
            service = _digest("service", release.tag, client)
            runner = _digest("runner", release.tag, client)
        except RegistryTagNotFoundError:
            if now - release.published_at >= grace:
                raise
            logger.info(
                "Release %s has no image tag in the registry yet; the build may still run.",
                release.tag,
            )
            continue
        if (service, runner) == (cluster.service, cluster.runner):
            return release
    return None


def _digest(image: str, tag: str, client: httpx2.Client) -> str:
    reference = f"{CONST_ROADMAP_RELEASE_IMAGE_PREFIX}/{image}:{tag}"
    return tag_digest(reference, client, timeout=DEFAULT_HTTP_TIMEOUT_SECONDS)


def publishes_release_images(repo: str) -> bool:
    """Whether `repo` publishes the Service and runner images named by
    `CONST_ROADMAP_RELEASE_IMAGE_PREFIX` (#7062)."""
    _, _, image_repo = CONST_ROADMAP_RELEASE_IMAGE_PREFIX.partition("/")
    return RepoRef(repo).key == RepoRef(image_repo).key


__all__ = ["RolledDigests", "cluster_digests", "live_release", "publishes_release_images"]
