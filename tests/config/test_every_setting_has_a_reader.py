"""Each setting that `Settings` declares has a reader, or an allowlist entry with its reason (#11313).

The guard resolves a name: it searches the words of each `.py` file of `src/devops_cli` other than
`config/settings.py` for the field name. It has two limits. A setting whose field name another
module uses for another purpose passes the guard, as `service.poll_interval_seconds` did with the
argument of `devops_cli.argo.gitops`. The guard does not check the keys of a list entry, such as
those of `roadmap.model_trials`.
"""

from __future__ import annotations

import re
from pathlib import Path

from devops_cli.config.settings import Settings, _field_keys

_SOURCE = Path(__file__).resolve().parents[2] / "src" / "devops_cli"

# Each declared setting whose field name no module of `src/devops_cli` names, with its reader or
# the open item that adds it.
ALLOWLIST: dict[str, str] = {
    "gitea.argocd_username": (
        "read through `dotted_get` by the `[secret.entry.setting]` row of `cluster-secrets.toml`"
    ),
    "roadmap.stage.branch_runs": "#11390 sets the stage row to accept only 1",
    "roadmap.implement.branch_runs": "#11390 sets the implement row to accept only 1",
    "roadmap.refine.branch_runs": "#11390 builds the reader of the refine row",
}


def _source_words() -> set[str]:
    """Each word of the `.py` files of `src/devops_cli` other than `config/settings.py`."""
    files = (path for path in _SOURCE.rglob("*.py") if path != _SOURCE / "config" / "settings.py")
    return {word for path in files for word in re.findall(r"\w+", path.read_text(encoding="utf-8"))}


def test_every_setting_has_a_reader_or_an_allowlist_reason() -> None:
    """Each declared setting with no reader is a key of the allowlist."""
    words = _source_words()
    without_reader = {key for key in _field_keys(Settings) if key.rsplit(".", 1)[-1] not in words}

    assert without_reader <= set(ALLOWLIST)


def test_each_allowlist_key_is_a_declared_setting_and_names_its_reason() -> None:
    """An allowlist entry names a declared setting, and its reason is not empty."""
    assert set(ALLOWLIST) <= set(_field_keys(Settings))
    assert [key for key, reason in ALLOWLIST.items() if not reason.strip()] == []
