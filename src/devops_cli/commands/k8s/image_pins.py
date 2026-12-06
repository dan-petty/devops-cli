"""`devops k8s image-pins`: resolve each image that an Argo CD Application pins (#1994)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.config.defaults import DEFAULT_HTTP_TIMEOUT_SECONDS
from devops_cli.dry_run.state import set_dry_run
from devops_cli.exceptions.k8s import ImagePinError
from devops_cli.http.egress import EgressLevel
from devops_cli.http.entry import http_client
from devops_cli.k8s.environment import resolve_environment
from devops_cli.k8s.image_pins import (
    ImagePins,
    PinResolution,
    collect_image_pins,
    collect_kustomization_pins,
    resolve_image_pins,
)
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    TableColumn,
    TablePayload,
    print,
    print_dry_run_command,
    print_info,
    print_success,
)


def _result_text(resolution: PinResolution) -> str:
    return resolution.digest or f"not resolved: {resolution.error}"


def _failure_text(resolution: PinResolution) -> str:
    return MESSAGES.k8s.image_pins_failure.format(
        image=resolution.image,
        applications=", ".join(resolution.applications),
        registry=resolution.registry,
        error=resolution.error,
    )


def _print_exceptions(pins: ImagePins) -> None:
    """Name the managed repositories, the chart images that pass with no digest, and the images
    that are not resolved."""
    if pins.managed:
        print_info(MESSAGES.k8s.image_pins_managed.format(repositories=", ".join(pins.managed)))
    if pins.chart_versioned:
        print_info(
            MESSAGES.k8s.image_pins_chart_versioned.format(
                count=len(pins.chart_versioned), images=", ".join(pins.chart_versioned)
            )
        )
    if pins.local:
        print_info(MESSAGES.k8s.image_pins_local.format(images=", ".join(pins.local)))


def k8s_image_pins(
    target: Annotated[
        Path | None, typer.Argument(help=HELP.k8s.image_pins_target, show_default=False)
    ] = None,
    k8s_dir: Annotated[Path | None, typer.Option("--k8s-dir", help=HELP.k8s.k8s_dir)] = None,
    managed: Annotated[
        list[str] | None,
        typer.Option("--managed", help=HELP.k8s.image_pins_managed, show_default=False),
    ] = None,
    dry_run: Annotated[bool, typer.Option("--dry-run", help=HELP.options.dry_run)] = False,
) -> None:
    """Render each Argo CD Application of the environment tree, or the kustomization folder
    TARGET, and resolve each image it pins in its registry, as an anonymous client, without pulling
    it: a HEAD request of its manifest, which Docker Hub does not count against the anonymous
    allowance of the network's public address. A path source applies the `kustomize.images` of its
    Application before the build. A git source of another public repository is
    fetched at its revision. Exits 1, before it resolves an image, when a non-cluster image has
    no digest and is not untagged under an operator version field, unless Image Updater moves it,
    --managed names its repository, or only a chart names it: no value file of its source names the
    tag, so the chart version fixes the image. Exits 1 when a registry does not hold an image or refuses the
    read. Exits 1 too when the tree holds no Application, or the renders name no image. The CI job
    `image-pins` runs the check of the folder `k8s/devops` on a pull request that changes it."""
    set_dry_run(dry_run)
    pins = (
        collect_kustomization_pins(target, managed=managed or ())
        if target is not None
        else collect_image_pins(resolve_environment(k8s_dir), managed=managed or ())
    )
    if pins.latest:
        raise ImagePinError(
            MESSAGES.k8s.image_pins_latest.format(
                count=len(pins.latest),
                detail="; ".join(
                    MESSAGES.k8s.image_pins_latest_image.format(
                        image=image, applications=", ".join(applications)
                    )
                    for image, applications in pins.latest.items()
                ),
            )
        )
    if pins.unpinned:
        raise ImagePinError(
            MESSAGES.k8s.image_pins_unpinned.format(
                count=len(pins.unpinned),
                detail="; ".join(
                    MESSAGES.k8s.image_pins_latest_image.format(
                        image=image, applications=", ".join(applications)
                    )
                    for image, applications in pins.unpinned.items()
                ),
            )
        )
    resolutions: list[PinResolution] = []
    if pins.pinned and not dry_run:
        # registry.k8s.io answers a manifest request with a redirect to the host that stores it.
        with http_client(EgressLevel.PUBLIC, follow_redirects=True) as client:
            resolutions = resolve_image_pins(pins, client, timeout=DEFAULT_HTTP_TIMEOUT_SECONDS)
    if resolutions:
        print(
            TablePayload(
                title=MESSAGES.k8s.table_title_image_pins,
                columns=[
                    TableColumn(header="Image"),
                    TableColumn(header="Applications"),
                    TableColumn(header="Registry"),
                    TableColumn(header="Result"),
                ],
                rows=[
                    [r.image, ", ".join(r.applications), r.registry, _result_text(r)]
                    for r in resolutions
                ],
            )
        )
    _print_exceptions(pins)
    if dry_run:
        for command in pins.fetches:
            print_dry_run_command(list(command))
        print_info(MESSAGES.k8s.image_pins_dry_run)
        return
    failures = [r for r in resolutions if not r.resolved]
    if failures:
        raise ImagePinError(
            MESSAGES.k8s.image_pins_failed.format(
                count=len(failures), detail="; ".join(_failure_text(r) for r in failures)
            )
        )
    print_success(MESSAGES.k8s.image_pins_resolved.format(count=len(resolutions)))
