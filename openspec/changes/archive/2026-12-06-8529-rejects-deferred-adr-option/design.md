# Design

## Decisions
- Match only the documented `deferred until` wording (`_DEFERRED_OPTION`) via `_says_deferred(option)` in `rejects()`, returning `False` when no non-deferred naming option remains (and returning `False` whenever any naming option says chosen/adopted).
- Keep non-`deferred until` options unchanged so ADR 0018 census replay preserves `True` for `kubernetes-sigs/agent-sandbox`.

## Rejected alternatives
- Matching bare `deferred` anywhere in an option: rejected because it alters the legacy ADR 0018 census case.
- Checking word position relative to the tool name: unnecessary because the option status follows the subject.
