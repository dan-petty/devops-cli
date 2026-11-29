"""Bootstrap Minikube Kubernetes cluster with GPU acceleration and deploy stacks."""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

import typer

import devops_cli.commands.k8s.cluster_runtime as runtime
import devops_cli.commands.k8s.networking as net
import devops_cli.commands.k8s.stack_lifecycle as stack_life
from devops_cli.config.defaults import DEFAULT_K8S_ALL_STACK
from devops_cli.dry_run import dry_run_class, is_dry_run
from devops_cli.lang import HELP, MESSAGES
from devops_cli.output import (
    print_error,
    print_info,
    print_success,
)


@dry_run_class("request-plan")
def bootstrap(
    k8s_dir: Annotated[
        Path | None, typer.Option("--dir", "-d", help=HELP.k8s.manifests_dir)
    ] = None,
    auto_start: Annotated[
        bool, typer.Option("--auto-start/--no-auto-start", help=HELP.k8s.auto_start)
    ] = True,
    stack: Annotated[
        str,
        typer.Option("--stack", "-s", help=HELP.k8s.stack),
    ] = DEFAULT_K8S_ALL_STACK,
    dry_run: Annotated[
        bool,
        typer.Option("--dry-run", help=HELP.options.dry_run),
    ] = False,
) -> None:
    """Bootstrap homelab Kubernetes cluster with Minikube, Calico, and ingress."""
    from devops_cli.k8s.environment import resolve_environment

    env = resolve_environment(k8s_dir, write=not (dry_run or is_dry_run()))
    # deploy-stack, the last step, refuses an empty tree: refuse it before minikube starts.
    env.require_applications()
    if dry_run or is_dry_run():
        from devops_cli.dry_run.requests import render_request_plan
        from devops_cli.k8s.manifest_plans import plan_k8s_bootstrap

        requests = plan_k8s_bootstrap(k8s_dir=env.root, stack=stack, auto_start=auto_start)
        render_request_plan("devops k8s bootstrap", requests)
        return

    if not runtime._minikube_running():
        if auto_start:
            print_info(MESSAGES.k8s.starting_minikube, prefix=False)
            started, msg = runtime._start_minikube()
            if not started:
                print_error(MESSAGES.k8s.failed_start_minikube, prefix=False)
                raise typer.Exit(1)
            print_success(msg, prefix=False)
        else:
            print_error(
                MESSAGES.k8s.minikube_not_running,
                prefix=False,
            )
            raise typer.Exit(1)
    else:
        runtime._run_cmd(["minikube", "update-context"], check=False)

    stack_life.deploy_stack(k8s_dir=env.root, stack=stack)
    net.configure_urls(stack=stack, context="minikube")
