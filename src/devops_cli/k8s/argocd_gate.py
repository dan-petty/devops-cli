"""Discovery of the Argo CD Applications of an environment tree (#5131).

Modules that read the Applications of an environment tree import `discover_argocd_applications`
from here.
"""

from __future__ import annotations

from collections.abc import Iterable
from pathlib import Path
from typing import Any

import yaml


def _load_applications_from_file(file_path: Path) -> list[tuple[str, dict[str, Any]]]:
    """Load kind: Application documents from a single yaml file."""
    if file_path.name == "projects.yaml" or file_path.suffix.lower() not in (".yaml", ".yml"):
        return []
    try:
        content = file_path.read_text(encoding="utf-8")
        docs = list(yaml.safe_load_all(content))
    except yaml.YAMLError, OSError, UnicodeDecodeError:
        return []
    apps: list[tuple[str, dict[str, Any]]] = []
    for doc in docs:
        if isinstance(doc, dict) and doc.get("kind") == "Application":
            name = doc.get("metadata", {}).get("name")
            if isinstance(name, str) and name:
                apps.append((name, doc))
    return apps


def discover_argocd_applications(application_dirs: Iterable[Path]) -> dict[str, dict[str, Any]]:
    """Discover every kind: Application in the folders of the Applications of a tree
    (`EnvironmentTree.application_dirs`)."""
    apps: dict[str, dict[str, Any]] = {}
    for target_dir in application_dirs:
        if not target_dir.is_dir():
            continue
        for file_path in sorted(target_dir.iterdir()):
            for name, doc in _load_applications_from_file(file_path):
                apps[name] = doc
    return apps
