"""Model-tier trials for roadmap workflows (#5177).

Provides:
- Deterministic SHA-256 item routing (`is_candidate_item`, `resolve_task_model_choice`) so `share`
  trials send a stable fraction of items to the candidate without mutating task settings.
- Trial lookup helpers for both `share` and `shadow` trials (`active_trial`).
"""

from __future__ import annotations

import hashlib
from collections.abc import Sequence

from devops_cli.config.settings import ModelTrialConfig, TrialMode


def active_trial(
    trials: Sequence[ModelTrialConfig],
    task: str,
    *,
    mode: TrialMode | None = None,
) -> ModelTrialConfig | None:
    """Return the first active trial configured for `task` (and `mode` if given)."""
    for entry in trials:
        if entry.task != task:
            continue
        if mode is not None and entry.mode is not mode:
            continue
        return entry
    return None


def active_shadow_trial(
    trials: Sequence[ModelTrialConfig],
    point_name: str,
) -> ModelTrialConfig | None:
    """Return a configured `shadow` trial targeting a decision point or `decision_model` (#5177)."""
    for key in (point_name, "decision_model", "decision"):
        found = active_trial(trials, key, mode=TrialMode.SHADOW)
        if found is not None:
            return found
    return None


def is_candidate_item(item: int, share: float, *, trial_name: str = "") -> bool:
    """Stable SHA-256 low-32-bit hash assignment sending `share` of items to candidate (#5177)."""
    if share <= 0.0:
        return False
    if share >= 1.0:
        return True
    key = f"{trial_name}:{item}" if trial_name else str(item)
    digest = hashlib.sha256(key.encode("utf-8")).digest()
    bucket = int.from_bytes(digest[-4:], "big")
    return bucket < share * (1 << 32)


def resolve_task_model_choice(
    task: str,
    current_model: str,
    *,
    trials: Sequence[ModelTrialConfig],
    item: int | None = None,
    trial: ModelTrialConfig | None = None,
) -> tuple[str, ModelTrialConfig | None, bool]:
    """Resolve `(selected_model, active_trial, routed_to_candidate)` for `task` and `item`."""
    selected_trial = trial or active_trial(trials, task, mode=TrialMode.SHARE)
    if selected_trial is None or selected_trial.mode is not TrialMode.SHARE or item is None:
        return current_model, selected_trial, False
    if is_candidate_item(item, selected_trial.share, trial_name=selected_trial.trial_name):
        return selected_trial.candidate, selected_trial, True
    return current_model, selected_trial, False


__all__ = [
    "active_shadow_trial",
    "active_trial",
    "is_candidate_item",
    "resolve_task_model_choice",
]
