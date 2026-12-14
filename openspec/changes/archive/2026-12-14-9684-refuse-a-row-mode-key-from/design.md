# Design

## Context

See `proposal.md` - Why. `load_settings` (`src/devops_cli/config/settings.py:3558`) reads `_config_layers` (`:3411`) and builds the settings from `setting_sources` (`:3464`). The override file is the path that `override_config_path` gives (`:3352`). `_config_layers` reads its whole mapping into `ConfigLayers.override` with no key check (`:3373-3389`, `:3434-3441`). `setting_sources` puts that mapping above the project file and the global file, and below the variables (`:3464-3483`).

A row mode is `RowMode = Literal["off", "plan", "on"]` (`src/devops_cli/config/defaults.py:1171`). The 16 fields of that type sit in the nested section models of `Settings.roadmap` (`src/devops_cli/config/settings.py:2637-2666`), for example `AlternativesConfig.references` (`:1945`), `RoadmapBrainConfig.mode` (`:1970`) and `RoadmapFixConflictConfig.tier1_mode` (`:2072`). Each field carries `Variable()` (`src/devops_cli/config/env.py:35-44`), so the variable layer also sets a row mode. The issue records that layer as a known limit.

ADR 0048, section Row modes (`docs/adr/0048-job-limits-are-settings-with-soft-caps-and-hard-ceilings.md:44-48`), gives the mode to the merge of a person in the product base. The product base ConfigMap sets the modes (`k8s/devops/configmap.yaml:245-298`), and a person merges each change of that file.

## Goals / Non-Goals

**Goals:**

- Refuse each row-mode key in the override layer, with a typed error that names the key and the file.
- Derive the set from the `Settings` model, so a new or renamed row needs no edit to the guard.
- Keep the project file, the global file and the product base ConfigMap unchanged.
- State the rule in the generated configuration guide and in the cluster document.

**Non-Goals:**

- Change the variable layer. The issue records it as a known limit.
- Change a row mode of a live configuration or a manifest.
- Add a hand-written list of keys or a new dependency.

## Decisions

### Decision 1: Walk the nested `Settings` models at load time

Add a helper `_row_mode_keys(model: type[BaseModel], prefix: str = "") -> Iterator[str]` to `src/devops_cli/config/settings.py`. It reads `model.model_fields`. For each field, it tests whether the annotation is the `RowMode` type with `typing.get_origin(annotation) is Literal and typing.get_args(annotation) == typing.get_args(RowMode)`; a match gives the dotted key. Do not write `annotation == RowMode` or `annotation is RowMode`: the `mypy --strict src` hook (`.pre-commit-config.yaml:224-226`) refuses both forms with `comparison-overlap` (`Non-overlapping equality check` and `Non-overlapping identity check`), because pydantic types `FieldInfo.annotation` as `TypeForm[Any] | None`. When the annotation is a `BaseModel` subclass, it walks that model with the field name as a prefix. It does not walk a list or a dict, because a settings key is a model field and no `RowMode` field sits in a list or a dict.

The probe of the plan run printed 16 keys:

```bash
uv run python -c "
import typing
from typing import Literal

from pydantic import BaseModel
from devops_cli.config.defaults import RowMode
from devops_cli.config.settings import Settings

def walk(model, prefix=''):
    for name, field_info in model.model_fields.items():
        annotation = field_info.annotation
        if (
            typing.get_origin(annotation) is Literal
            and typing.get_args(annotation) == typing.get_args(RowMode)
        ):
            yield prefix + name
        elif isinstance(annotation, type) and issubclass(annotation, BaseModel):
            yield from walk(annotation, prefix + name + '.')

keys = sorted(walk(Settings))
print(len(keys))
print('\n'.join(keys))
"
```

Output: `16`, then `roadmap.alternatives.adr_conflicts` through `roadmap.usage_errors.mode`. `grep -c "Annotated\[RowMode" src/devops_cli/config/settings.py` prints 16.

### Decision 2: Check the override mapping in `setting_sources`

Add `_refuse_row_mode_in_override(layers: ConfigLayers) -> None` and call it at the start of `setting_sources`. For each key of `_row_mode_keys(Settings)`, it calls the existing `_holds` (`src/devops_cli/config/settings.py:3488`) on `layers.override` with the key split on `.`. A key that is present raises `ConfigurationError` with `key=key` and the message that names `layers.override_path`. `setting_sources` runs on every load (`load_settings` calls it at `:3568`), so a cache hit of `_config_layers` cannot skip the rule.

### Decision 3: Refuse the override layer only

The guard reads `layers.override` and no other mapping. The project file, the global file and the product base ConfigMap keep their modes. The variable layer stays out of scope, as the issue records.

### Decision 4: Raise `ConfigurationError` with the dotted key

`ConfigurationError` already carries `key` and is the error that `load_settings` raises for a configuration fault (`src/devops_cli/exceptions/config.py:10-27`). The message goes in `ConfigErrorMessages` beside `not_mapping` (`src/devops_cli/lang/en/errors.py:192`), for example:

```text
The override file {path} cannot set the row mode {key}: the merge of a person in the product base sets a row mode (ADR 0048).
```

## Rejected alternatives

- **Read only the top-level fields of `Settings`.** `Settings.model_fields["roadmap"].annotation` is `RoadmapConfig` (probe), and every `RowMode` field sits under it. A top-level read finds no `RowMode` field and the guard refuses nothing.
- **Keep a hand-written key list.** The model holds 16 such fields today (`grep -c "Annotated\[RowMode" src/devops_cli/config/settings.py` prints 16). A new row adds a field, and a hand list would miss it with no check. The walk has no such gap.
- **Check in `_config_layers`.** The cache returns a hit before the read (`src/devops_cli/config/settings.py:3434-3441`), so a check there would be skipped on a cached load. The function also only reads files and does not build the sources.
- **Check in `MappingSource`.** `MappingSource` wraps any mapping (`src/devops_cli/config/settings.py:3274-3286`), including the fixed telemetry mapping at `:3600`, and it knows no layer. It cannot tell the override file from the project file.
- **Refuse every config layer.** ADR 0048 gives the mode to the merge of a person in the product base, and `k8s/devops/configmap.yaml:245-298` sets the modes. Refusing the product base would stop the cluster.
- **Refuse the override and the variable layer.** Each `RowMode` field carries `Variable()` (`src/devops_cli/config/env.py:35-44`), so the variable layer also sets a mode. The issue records that layer as a known limit, and no manifest in `k8s/` sets such a variable today (`grep -rn "DEVOPS_CLI_ROADMAP_.*_MODE" k8s/` prints nothing).
- **Raise `ValueError`.** It loses the typed `key` and breaks the domain error contract of `CONTRIBUTING.md`, section 1. `ConfigurationError` already extends `ValueError` (`src/devops_cli/exceptions/config.py:10`).
- **Log a warning and ignore the key.** It does not refuse the override, so the row can still turn `on`.

## Risks / Trade-offs

- A live override that sets a row mode stops the Service at its next load. The issue records that the homelab patch sets no `roadmap.*` key at `dc98f40`; this checkout does not hold that repository, so the post-merge `kubectl -n devops rollout status deploy/roadmap-service` check is the proof. If the live override holds such a key, the fix is a homelab pull request that removes it.
- The variable layer still sets a mode above the override. No manifest in `k8s/` sets one today, and the issue records the limit. A later item can extend the guard to the variable layer.
- A new `RowMode` field outside `roadmap` also gets the guard. That is the intended behavior: the guard covers each field of the type.

## Migration Plan

The guard ships with the release. No data or manifest migration is necessary. Rollback is a revert of the change.

## Open Questions

None.
