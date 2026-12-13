"""The one loader of `soft_cap_defaults.json`: the soft cap of each roadmap job (#9116).

The file holds one signal for each soft cap: the value that the weekly fit set, the default, and
the ceiling that the reviewers set. A job reads its soft cap here, not in the fit module
(`outcome_fit`), which only fits and writes the file. A setting that has a set value pins its cap
above the file value. No cap passes the lower of the ceiling of the file and the hard cap of the
code.
"""

from __future__ import annotations

from pathlib import Path
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, ConfigDict

from devops_cli.config.settings import load_settings
from devops_cli.exceptions.validation import ValidationError as DevOpsValidationError
from devops_cli.lang import MESSAGES

if TYPE_CHECKING:
    from devops_cli.config.settings import Settings

SOFT_CAP_DEFAULTS_FILE: Final[Path] = Path(__file__).with_name("soft_cap_defaults.json")

# The setting that pins each signal: the section of `roadmap` and the field of the section.
_SETTING_OF: Final[dict[str, tuple[str, str]]] = {
    "fix_conflict.soft_cap_rounds": ("fix_conflict", "soft_cap_rounds"),
    "implement.repair_rounds": ("fix_checks", "soft_cap_rounds"),
    "refine.max_tries": ("refine", "max_tries"),
}


class SoftCapEntry(BaseModel):
    """One reviewed soft-cap setting with its default, hard ceiling, and pin state."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    signal: str
    job: str
    value: float
    default: float
    ceiling: float
    pinned: bool = False
    source: str = "default"


class SoftCapDefaults(BaseModel):
    """Repository soft-cap data file read and updated by the weekly Phase B fit."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    signals: dict[str, SoftCapEntry]


def load_soft_cap_defaults(path: Path = SOFT_CAP_DEFAULTS_FILE) -> SoftCapDefaults:
    """The signals of the file at `path`."""
    return SoftCapDefaults.model_validate_json(path.read_text(encoding="utf-8"))


def soft_cap_signals(path: Path = SOFT_CAP_DEFAULTS_FILE) -> tuple[str, ...]:
    """The names of the signals of the file, sorted."""
    return tuple(sorted(load_soft_cap_defaults(path).signals))


def soft_cap_value(
    signal: str,
    hard_cap: int,
    *,
    settings: Settings | None = None,
    path: Path = SOFT_CAP_DEFAULTS_FILE,
) -> int:
    """The soft cap of `signal`: the value of the setting when it has a set value, else the value
    of the file. It never passes the ceiling of the file or `hard_cap`, the hard cap of the code."""
    entry = load_soft_cap_defaults(path).signals.get(signal)
    if entry is None or signal not in _SETTING_OF:
        raise DevOpsValidationError(MESSAGES.roadmap.soft_cap_unknown_signal.format(signal=signal))
    section_name, field = _SETTING_OF[signal]
    section = getattr((settings or load_settings()).roadmap, section_name)
    wanted = getattr(section, field) if field in section.model_fields_set else entry.value
    return int(min(wanted, entry.ceiling, hard_cap))


__all__ = [
    "SOFT_CAP_DEFAULTS_FILE",
    "SoftCapDefaults",
    "SoftCapEntry",
    "load_soft_cap_defaults",
    "soft_cap_signals",
    "soft_cap_value",
]
