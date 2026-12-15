"""Dev Container configuration invariants: what the committed files under `.devcontainer/` hold."""

from __future__ import annotations

import json
import tomllib
from pathlib import Path

from tests.support.paths import REPO_ROOT

DEVCONTAINER = REPO_ROOT / ".devcontainer"


def _config_label(path: Path) -> str:
    """Return the path of a config as the repository holds it."""
    try:
        return str(path.relative_to(REPO_ROOT))
    except ValueError:
        return str(path)


def _config_of(path: Path) -> dict[str, object]:
    """Return the config that a `devcontainer.json` holds."""
    return json.loads(path.read_text(encoding="utf-8"))


def _feature_options(config: dict[str, object]) -> dict[str, dict[str, object]]:
    """Return the options of each feature of a config, keyed by the feature id."""
    features = config.get("features")
    if not isinstance(features, dict):
        return {}
    return {
        feature: options if isinstance(options, dict) else {}
        for feature, options in features.items()
    }


def _unresolved_feature_violations(path: Path, config: dict[str, object]) -> list[str]:
    """Return one message for each feature that the lockfile beside the config does not resolve."""
    lock_path = path.with_name("devcontainer-lock.json")
    lock = _config_of(lock_path) if lock_path.is_file() else {}
    resolved = lock.get("features")
    return [
        f"{_config_label(path)}: {feature} has no resolved digest in {lock_path.name}"
        for feature in _feature_options(config)
        if not (
            isinstance(resolved, dict)
            and isinstance(resolved.get(feature), dict)
            and resolved[feature].get("resolved")
        )
    ]


def _devcontainer_configs() -> list[Path]:
    """Return the config of the workspace, of the image and of any other config of the tree."""
    return sorted(DEVCONTAINER.rglob("devcontainer.json"))


def test_the_lockfile_beside_each_devcontainer_config_resolves_its_features() -> None:
    """The image build runs with `--frozen-lockfile`, so a feature that the lockfile beside the
    config does not resolve is a feature that the build cannot install (#3612)."""
    violations = [
        message
        for path in _devcontainer_configs()
        for message in _unresolved_feature_violations(path, _config_of(path))
    ]

    assert violations == []


def test_a_feature_without_a_resolved_digest_is_a_violation(tmp_path: Path) -> None:
    """The reader names each feature that the lockfile beside the config does not resolve
    (#3612)."""
    feature = "ghcr.io/devcontainers/features/docker-in-docker:2"
    path = tmp_path / "devcontainer.json"
    config = {"features": {feature: {}}}

    assert _unresolved_feature_violations(path, config) == [
        f"{path}: {feature} has no resolved digest in devcontainer-lock.json"
    ]
    (tmp_path / "devcontainer-lock.json").write_text(
        json.dumps({"features": {feature: {"resolved": "ghcr.io/example@sha256:0"}}}),
        encoding="utf-8",
    )
    assert _unresolved_feature_violations(path, config) == []


def _wheel_force_include_sources(pyproject: Path) -> list[str]:
    """Return every source path listed in `[tool.hatch.build.targets.wheel.force-include]`."""
    data = tomllib.loads(pyproject.read_text(encoding="utf-8"))
    force_include = (
        data.get("tool", {})
        .get("hatch", {})
        .get("build", {})
        .get("targets", {})
        .get("wheel", {})
        .get("force-include", {})
    )
    return sorted(force_include) if isinstance(force_include, dict) else []


def _missing_wheel_force_includes(dockerfile: Path, sources: list[str]) -> list[str]:
    """Return one message for each `force-include` file omitted from a stage that copies both
    `pyproject.toml` and `src/` to build the wheel."""
    stages: list[tuple[str, set[str]]] = []
    for raw in dockerfile.read_text(encoding="utf-8").splitlines():
        tokens = raw.strip().split()
        if not tokens:
            continue
        cmd = tokens[0].upper()
        if cmd == "FROM":
            name = tokens[3] if len(tokens) >= 4 and tokens[2].upper() == "AS" else "<unnamed>"
            stages.append((name, set()))
        elif cmd == "COPY" and stages:
            copy_sources = [tok for tok in tokens[1:-1] if not tok.startswith("--")]
            stages[-1][1].update(tok.rstrip("/") for tok in copy_sources)
    label = _config_label(dockerfile)
    return [
        f"{label} stage {stage} omits wheel force-include {src}"
        for stage, copied in stages
        if "pyproject.toml" in copied and "src" in copied
        for src in sources
        if src not in copied
    ]


def test_every_package_builder_dockerfile_copies_all_wheel_force_includes() -> None:
    """Every Dockerfile stage that builds the wheel copies every `force-include` file from
    `pyproject.toml`, and `.dockerignore` allows it (#10197)."""
    sources = _wheel_force_include_sources(REPO_ROOT / "pyproject.toml")
    assert sources
    dockerignore_lines = set((REPO_ROOT / ".dockerignore").read_text(encoding="utf-8").splitlines())
    missing_allow = [src for src in sources if f"!{src}" not in dockerignore_lines]
    assert missing_allow == []

    violations = [
        message
        for dockerfile in (REPO_ROOT / "Dockerfile", DEVCONTAINER / "Dockerfile")
        for message in _missing_wheel_force_includes(dockerfile, sources)
    ]
    assert violations == []


def test_missing_wheel_force_include_is_reported(tmp_path: Path) -> None:
    """The Dockerfile check names each `force-include` file omitted from a package-building stage
    while ignoring lock-only stages that do not copy `src/` (#10197)."""
    dockerfile = tmp_path / "Dockerfile"
    dockerfile.write_text(
        "FROM base AS lock\n"
        "COPY pyproject.toml uv.lock ./\n"
        "FROM venv AS builder\n"
        "COPY pyproject.toml README.md /tmp/pkg/\n"
        "COPY src/ /tmp/pkg/src/\n"
    )

    assert _missing_wheel_force_includes(dockerfile, [".gitleaks.toml"]) == [
        f"{dockerfile} stage builder omits wheel force-include .gitleaks.toml"
    ]
    dockerfile.write_text(
        "FROM venv AS builder\n"
        "COPY pyproject.toml README.md .gitleaks.toml /tmp/pkg/\n"
        "COPY src/ /tmp/pkg/src/\n"
    )
    assert _missing_wheel_force_includes(dockerfile, [".gitleaks.toml"]) == []
