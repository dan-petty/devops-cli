"""Guard against eager module-level imports of statsmodels, scipy, and pandas (#9197)."""

from __future__ import annotations

import subprocess
import sys

import pytest


@pytest.mark.live("python", "python3")
def test_mcp_server_and_roadmap_imports_without_statsmodels() -> None:
    """Importing `devops_cli.ai.mcp.server` (which loads every command module via
    `generate_mcp_tools`) and `devops_cli.commands.roadmap` must not import `statsmodels`,
    `scipy`, or `pandas` (#9197)."""
    script = (
        "import sys; "
        "import devops_cli.ai.mcp.server; "
        "import devops_cli.commands.roadmap; "
        "loaded = sorted({'statsmodels', 'scipy', 'pandas'} & set(sys.modules)); "
        "assert not loaded, f'Unexpected heavy imports at startup: {loaded}'"
    )
    result = subprocess.run(
        [sys.executable, "-c", script],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    assert result.returncode == 0, result.stderr or result.stdout
