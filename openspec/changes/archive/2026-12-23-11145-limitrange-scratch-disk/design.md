# Design

## Decisions
Use one namespace-wide `LimitRange` (`scratch-disk`) with `defaultRequest: 256Mi` and `default: 10Gi` for `ephemeral-storage` on `Container`, and omit `max` so the 17 GiB runner Job container remains valid. Record the store-limit rule as `ST6` in `docs/SERVICE_PATTERNS.md`.

## Rejected alternatives
Adding `sizeLimit` to every `emptyDir` across 21 WorkflowTemplates would duplicate the bound and miss future templates.
