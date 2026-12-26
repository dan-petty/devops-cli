"""The environment of the containers in the committed manifests of `k8s/`.

The read of the repository's manifests lives here, not in a test module (#6060).
"""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any, Final

import yaml

_ROOT: Final[Path] = Path(__file__).resolve().parents[2]
_MANIFESTS: Final[Path] = _ROOT / "k8s"
_INGEST: Final[Path] = _MANIFESTS / "devops" / "workflowtemplate-rag-ingest.yaml"
# The ConfigMaps that the volume `config` of a job of devops-cli projects into `/config`.
_CONFIG_MAPS: Final[tuple[str, ...]] = ("configmap.yaml", "configmap-overrides.yaml")
_PREFIX: Final[str] = "DEVOPS_CLI_"


def _entries(node: Any) -> Iterator[dict[str, Any]]:
    """Each environment entry below `node`: a mapping with a name and a value or its source."""
    if isinstance(node, list):
        for item in node:
            yield from _entries(item)
    elif isinstance(node, dict):
        if isinstance(node.get("name"), str) and ("value" in node or "valueFrom" in node):
            yield node
        for item in node.values():
            yield from _entries(item)


def variables_of(folder: Path = _MANIFESTS) -> dict[str, str]:
    """Each `DEVOPS_CLI_*` variable that a manifest below `folder` sets, with one file that sets
    it."""
    return {
        entry["name"]: str(manifest.relative_to(folder))
        for manifest in sorted(folder.rglob("*.yaml"))
        for entry in _entries(list(yaml.safe_load_all(manifest.read_text("utf-8"))))
        if entry["name"].startswith(_PREFIX)
    }


def ingest_environment(folder: Path) -> dict[str, str]:
    """The plain variables of the `rag-ingest` pod, with its configuration files and its data
    directory below `folder`. A variable that comes from a Secret is not in it."""
    template = yaml.safe_load(_INGEST.read_text("utf-8"))
    environment = {
        entry["name"]: str(entry["value"]) for entry in _entries(template) if "value" in entry
    }
    for name in _CONFIG_MAPS:
        config_map = yaml.safe_load((_INGEST.parent / name).read_text("utf-8"))
        for file, text in config_map["data"].items():
            (folder / file).write_text(text, "utf-8")
    for name in ("DEVOPS_CLI_CONFIG", "DEVOPS_CLI_CONFIG_OVERRIDE"):
        environment[name] = str(folder / Path(environment[name]).name)
    environment["DEVOPS_CLI_DATA_DIR"] = str(folder / "data")
    return environment
