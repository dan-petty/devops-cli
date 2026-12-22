"""Shared Vue 3, Hummingbird, OpenUI, and Chart.js asset helpers for cluster publishing (ADR 0075)."""

from __future__ import annotations

import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Final

ASSETS_DIR: Final[Path] = Path(__file__).with_name("assets")
# `make web-ui` writes this file and the copy of Chart.js from the same package (#11061).
CHART_JS_VERSION: Final[str] = (
    (ASSETS_DIR / "vendor" / "chart.js.version").read_text(encoding="utf-8").strip()
)
CHART_JS_REL_PATH: Final[str] = f"vendor/chart.js/{CHART_JS_VERSION}/chart.umd.min.js"
UI_CSS_REL_PATH: Final[str] = "ui/devops-ui.css"
UI_JS_REL_PATH: Final[str] = "ui/devops-ui.iife.js"


@dataclass(frozen=True)
class SharedAsset:
    """One packaged web asset mirrored to the cluster content store or local rebuild directory."""

    rel_key: str
    local_path: Path


def shared_assets() -> tuple[SharedAsset, ...]:
    """Return the packaged Chart.js and Vue + Hummingbird + OpenUI assets in deterministic order."""
    return (
        SharedAsset(
            rel_key=CHART_JS_REL_PATH,
            local_path=ASSETS_DIR / "vendor" / "chart.umd.min.js",
        ),
        SharedAsset(
            rel_key=UI_CSS_REL_PATH,
            local_path=ASSETS_DIR / "ui" / "devops-ui.css",
        ),
        SharedAsset(
            rel_key=UI_JS_REL_PATH,
            local_path=ASSETS_DIR / "ui" / "devops-ui.iife.js",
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
    """Copy packaged Chart.js and Vue + Hummingbird + OpenUI assets into `<folder>/<asset_dir_name>/`."""
    written: list[Path] = []
    root = folder / asset_dir_name
    for asset in shared_assets():
        dest = root / asset.rel_key
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(asset.local_path, dest)
        written.append(dest)
    return written
