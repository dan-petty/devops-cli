"""The size check of `.github/scripts/image-smoke.sh`, with a fake `docker` on PATH (#11927)."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

import pytest

from tests.support.paths import REPO_ROOT

# It prints the bytes of each layer for `docker history --human=false`, and passes each run.
DOCKER = """#!/bin/bash
case "$*" in
  history*--human=false*) printf '%s\\n' $LAYERS; exit "$HISTORY_EXIT" ;;
  *.Size*) echo "$INSPECT_SIZE" ;;
esac
"""


@pytest.mark.live("bash")
@pytest.mark.parametrize("target", ["runner", "mcp-server"])
@pytest.mark.parametrize(
    ("layers", "history_exit", "inspect_size", "passes"),
    [
        pytest.param("0 1000 2000", 0, "100000000000", True, id="small"),
        pytest.param("0 40000000000 60000000000", 0, "3000", False, id="large"),
        pytest.param("0 0", 0, "3000", False, id="no size"),
        pytest.param("1000 2000", 1, "3000", False, id="docker fails"),
    ],
)
def test_the_size_check_adds_the_unpacked_layers(
    tmp_path: Path, target: str, layers: str, history_exit: int, inspect_size: str, passes: bool
) -> None:
    """The size of `docker image inspect` depends on the image store and on the version of Docker,
    so the check adds the layers of `docker history`. It does not pass an image with no size."""
    docker = tmp_path / "docker"
    docker.write_text(DOCKER, encoding="utf-8")
    docker.chmod(0o755)

    done = subprocess.run(
        ["bash", str(REPO_ROOT / ".github/scripts/image-smoke.sh")],
        env={
            "PATH": f"{tmp_path}:{os.environ['PATH']}",
            "TARGET": target,
            "IMAGE_REF": "example",
            "LAYERS": layers,
            "HISTORY_EXIT": str(history_exit),
            "INSPECT_SIZE": inspect_size,
        },
        capture_output=True,
        text=True,
        check=False,
    )

    assert (done.returncode == 0) is passes, done.stdout + done.stderr
    if history_exit == 0:
        assert f" {sum(int(size) for size in layers.split())} bytes" in done.stdout
