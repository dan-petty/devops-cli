"""The flag `intake.duplicate_of` of an item that a fix already covers (#5509).

Intake adds the issues closed as completed and the pull requests merged in the last
`CONST_ROADMAP_INTAKE_FIXED_WINDOW_DAYS` days to the candidates of its duplicate search. When the
model names one of them as the same change, intake records the number and the time in the job
record of the item. The flag is a mark and nothing else: intake never closes or drops the item.
The stage job leaves a flagged item out for `CONST_ROADMAP_INTAKE_FLAG_HOLD_DAYS` days
(`flag_holds`). After that, `devops roadmap inbox` lists the item for an agent review of the flag.

A pull request flags only when it changed a path that the text of the candidate names
(`shares_path`): a shared theme with no shared path is not a fix of the same code.
"""

from __future__ import annotations

import logging
import re
from datetime import datetime, timedelta
from typing import TYPE_CHECKING, Final

from pydantic import BaseModel, ConfigDict

from devops_cli.config.constants import CONST_ROADMAP_INTAKE_FLAG_HOLD_DAYS
from devops_cli.roadmap.stores.store import IntakeRecordKey

if TYPE_CHECKING:
    from collections.abc import Iterable

    from devops_cli.roadmap.stores.store import Item

logger = logging.getLogger(__name__)

# A path of the text of a candidate: two or more parts split by `/`, the last with an extension.
_PATH: Final[re.Pattern[str]] = re.compile(r"(?<![\w./-])((?:[\w.-]+/)+[\w-]+\.\w+)(?![\w/])")


class DuplicateFlag(BaseModel):
    """The issue or pull request `number` that fixed the item before, flagged at `time`."""

    model_config = ConfigDict(frozen=True)

    number: int
    time: datetime

    def encoded(self) -> str:
        """The compact JSON that the job record holds."""
        return self.model_dump_json()


def recorded_flag(item: Item) -> DuplicateFlag | None:
    """The flag that the job record of `item` holds, or None when it holds none. A record that is
    no flag is logged and read as none, so it never stops a round."""
    recorded = item.job_record.get(IntakeRecordKey.DUPLICATE_OF)
    if not recorded:
        return None
    try:
        return DuplicateFlag.model_validate_json(recorded)
    except ValueError:
        logger.warning("The duplicate flag recorded on #%d is not a flag.", item.number)
        return None


def flag_holds(item: Item, now: datetime) -> DuplicateFlag | None:
    """The flag of `item` when it is younger than the hold of the stage job at `now`."""
    flag = recorded_flag(item)
    if flag is None or now - flag.time >= timedelta(days=CONST_ROADMAP_INTAKE_FLAG_HOLD_DAYS):
        return None
    return flag


def paths_in(text: str) -> frozenset[str]:
    """The repository paths that `text` names, such as `src/app/cache.py`."""
    return frozenset(found.removeprefix("./") for found in _PATH.findall(text))


def shares_path(text: str, changed: Iterable[str]) -> bool:
    """Whether a path of `changed` is a path that `text` names."""
    return not paths_in(text).isdisjoint(changed)
