"""`devops k8s check`: check an environment tree with devops-cli product code (#7387)."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

from devops_cli.dry_run import dry_run_class
from devops_cli.k8s.check import check_environment_tree
from devops_cli.k8s.environment import PRODUCT_OPTION, resolve_environment, resolve_product_root
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import print_error, print_success


@dry_run_class("no-external-request")
def k8s_check(
    k8s_dir: Annotated[Path | None, typer.Option("--k8s-dir", help=HELP.k8s.k8s_dir)] = None,
    product_dir: Annotated[
        Path | None, typer.Option(PRODUCT_OPTION, help=HELP.k8s.product_dir)
    ] = None,
) -> None:
    """Check an environment tree with devops-cli product rules and registries."""
    env = resolve_environment(k8s_dir)
    product_root = resolve_product_root(product_dir) if product_dir is not None else None
    findings = check_environment_tree(env, product_root=product_root)
    if findings:
        for finding in findings:
            print_error(finding, safe=True)
        raise typer.Exit(1)
    print_success(MESSAGES.k8s.environment_check_passed)
