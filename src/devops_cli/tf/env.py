"""The environment of an OpenTofu child that `devops tf` starts (#8208).

`run_subprocess` keeps ambient credentials out of a child, so an OpenTofu child sees neither the
settings of its Kubernetes state backend nor the token of its GitHub provider. This module gives a
child only what its root needs, and nothing else:

- A root that declares `backend "kubernetes"` gets `KUBE_CONFIG_PATH` and `KUBE_CTX`
  (the backend reads these, not `KUBECONFIG`), `KUBE_CONFIG_PATHS` and `KUBE_IN_CLUSTER_CONFIG`.
  When `KUBE_IN_CLUSTER_CONFIG` is true, it also gets `KUBERNETES_SERVICE_HOST` and
  `KUBERNETES_SERVICE_PORT`: the in-cluster configuration of client-go reads them (#9323).
  It gets no `KUBE_TOKEN` and no `KUBE_HOST`: a credential never passes from the environment.
- A root under `tf/github` gets the `GITHUB_TOKEN` of a person. An agent gets none: its plan
  holds the read-only token of `devops-settings-reader` (`devops_cli.tf.access`).

A value that is empty or still a placeholder such as `<context>` or `...` counts as unset.
"""

from __future__ import annotations

import json
import logging
import os
import re
from collections.abc import Mapping
from pathlib import Path
from typing import Final

import hcl2

from devops_cli.config.constants import CONST_K8S_SERVICE_HOST_ENV, CONST_TF_CONVERGE_KUBECONFIG
from devops_cli.core.caller import is_agent_caller
from devops_cli.core.process import run_subprocess
from devops_cli.tf.access import drift_github_env, is_github_stack_path

logger = logging.getLogger(__name__)

# A value that the person or a template left in place of a real one, such as `<token>` or `...`.
_PLACEHOLDER: Final = re.compile(r"<|\.\.\.")
_KUBERNETES_BACKEND: Final[str] = "kubernetes"
# Settings of the backend that pass as they are. Neither holds a credential.
_KUBE_PASSED: Final[tuple[str, ...]] = ("KUBE_CONFIG_PATHS", "KUBE_IN_CLUSTER_CONFIG")
# The address of the API server, which Kubernetes sets in each container of a pod. The in-cluster
# configuration of the backend (`rest.InClusterConfig` of client-go) reads both. Neither holds a
# credential: the backend reads the token of the ServiceAccount from its file.
_IN_CLUSTER_API_SERVER: Final[tuple[str, ...]] = (
    CONST_K8S_SERVICE_HOST_ENV,
    "KUBERNETES_SERVICE_PORT",
)
# The strings that go-cty converts to true for a bool setting such as `in_cluster_config`.
_CTY_TRUE: Final[frozenset[str]] = frozenset({"true", "1"})


def real_value(value: str | None) -> str | None:
    """`value`, or None when it is empty or still a placeholder such as `<token>`."""
    return value if value and not _PLACEHOLDER.search(value) else None


def _as_list(value: object) -> list[object]:
    """`value` as a list: HCL gives a list of blocks, JSON gives one object or a list."""
    return value if isinstance(value, list) else [value]


def _backend_names(path: Path) -> list[str]:
    """The backend types that a `.tf` or `.tf.json` file declares. A file that cannot be parsed
    declares none: OpenTofu accepts syntax that python-hcl2 does not, and reports the real errors
    itself."""
    try:
        text = path.read_text(encoding="utf-8")
        # python-hcl2 raises the parse errors of lark, a library of its own that this project does
        # not import.
        document = json.loads(text) if path.suffix == ".json" else hcl2.loads(text)
    except Exception as exc:  # noqa: BLE001
        logger.debug("Skipped %s: it cannot be parsed here: %s", path, exc)
        return []
    names: list[str] = []
    for block in _as_list(document.get("terraform", [])):
        for backend in _as_list(block.get("backend", [])) if isinstance(block, dict) else []:
            if isinstance(backend, dict):
                names.extend(name.strip('"') for name in backend)
    return names


def declares_kubernetes_backend(directory: Path) -> bool:
    """Whether a `.tf` or `.tf.json` file of `directory` has a `backend "kubernetes"` block."""
    paths = sorted([*directory.glob("*.tf"), *directory.glob("*.tf.json")])
    return any(_KUBERNETES_BACKEND in _backend_names(path) for path in paths)


def kube_backend_env(environ: Mapping[str, str] | None = None) -> dict[str, str]:
    """The settings of the Kubernetes backend, found with no edit: each variable that holds a real
    value, else the `KUBECONFIG` of the person, else the default kubeconfig. `KUBE_CTX` is the
    variable, else the current context of the kubeconfig; with none found, the backend picks its
    own. With the in-cluster setting on, the address of the API server passes too."""
    environ = os.environ if environ is None else environ
    env = {name: value for name in _KUBE_PASSED if (value := real_value(environ.get(name)))}
    if env.get("KUBE_IN_CLUSTER_CONFIG") in _CTY_TRUE:
        env.update(
            (name, value)
            for name in _IN_CLUSTER_API_SERVER
            if (value := real_value(environ.get(name)))
        )
    config = real_value(environ.get("KUBE_CONFIG_PATH"))
    kubeconfig = real_value(environ.get("KUBECONFIG"))
    if config is None and kubeconfig and os.pathsep in kubeconfig:
        env.setdefault("KUBE_CONFIG_PATHS", kubeconfig)
    elif config is None and not env:
        config = kubeconfig or str(Path.home() / CONST_TF_CONVERGE_KUBECONFIG)
    if config is not None:
        env["KUBE_CONFIG_PATH"] = config
    context = real_value(environ.get("KUBE_CTX"))
    if context is None and (config is not None or "KUBE_CONFIG_PATHS" in env):
        # With a list of kubeconfig files, kubectl reads `KUBECONFIG` itself.
        argv = ["kubectl", *(["--kubeconfig", config] if config else [])]
        probe = run_subprocess([*argv, "config", "current-context"], quiet=True)
        context = probe.stdout.strip() if probe.returncode == 0 else None
    if context:
        env["KUBE_CTX"] = context
    return env


def tf_child_env(
    directory: Path,
    *,
    environ: Mapping[str, str] | None = None,
    extra: Mapping[str, str] | None = None,
) -> dict[str, str] | None:
    """The variables that an OpenTofu child in `directory` needs on top of the filtered
    environment, or None when it needs none. `extra` wins over what this function finds."""
    environ = os.environ if environ is None else environ
    env: dict[str, str] = {}
    if declares_kubernetes_backend(directory):
        env.update(kube_backend_env(environ))
    if is_github_stack_path(directory):
        if "GITHUB_TOKEN" not in (extra or {}):
            from devops_cli.config.settings import load_settings

            if load_settings().service.github_app.drift_check:
                env.update(drift_github_env(directory))
        if "GITHUB_TOKEN" not in env and not is_agent_caller():
            token = real_value(environ.get("GITHUB_TOKEN"))
            if token:
                env["GITHUB_TOKEN"] = token
    env.update(extra or {})
    return env or None
