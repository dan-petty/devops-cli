"""Shared web asset helpers for project review HTML pages and cluster file share publishing."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Final

CHART_JS_VERSION: Final[str] = "4.6.3"
ASSETS_DIR: Final[Path] = Path(__file__).with_name("assets")
CHART_JS_REL_PATH: Final[str] = f"vendor/chart.js/{CHART_JS_VERSION}/chart.umd.min.js"
REPORT_JS_REL_PATH: Final[str] = "project-review/report.js"


@dataclass(frozen=True)
class SharedAsset:
    """One packaged web asset mirrored to the cluster content store or local rebuild directory."""

    rel_key: str
    local_path: Path


def shared_assets() -> tuple[SharedAsset, ...]:
    """Return the packaged Chart.js and report runtime assets in deterministic upload order."""
    return (
        SharedAsset(
            rel_key=CHART_JS_REL_PATH,
            local_path=ASSETS_DIR / "vendor" / "chart.umd.min.js",
        ),
        SharedAsset(
            rel_key=REPORT_JS_REL_PATH,
            local_path=ASSETS_DIR / "report.js",
        ),
    )


def asset_href(asset_base: str, rel_key: str) -> str:
    """Build a normalized relative URL for `rel_key` under `asset_base`."""
    base = asset_base.rstrip("/")
    rel = rel_key.lstrip("/")
    return f"{base}/{rel}" if base else rel


def bucket_asset_base(page_key: str) -> str:
    """Compute the relative path from `page_key` inside a bucket back to bucket-root `assets/`."""
    depth = max(0, len([part for part in page_key.strip("/").split("/")[:-1] if part]))
    prefix = "../" * depth
    return f"{prefix}assets"


def stage_local_assets(folder: Path, *, asset_dir_name: str = "assets") -> list[Path]:
    """Copy packaged Chart.js and report runtime assets into `<folder>/<asset_dir_name>/`."""
    written: list[Path] = []
    root = folder / asset_dir_name
    for asset in shared_assets():
        dest = root / asset.rel_key
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(asset.local_path, dest)
        written.append(dest)
    return written
