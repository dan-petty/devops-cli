# Design

## Decisions
- Preserve all 11 rule titles, `Plan it as the OpenSpec change openspec/changes/<issue>-<slug>/`, `The pre-push hooks are: ...`, `short_rule`, and every phrase checked by `test_agents_md.py` (`_PERSON_EXCEPTIONS`, `second agent in a separate session`, `retry at most 1 time`, `Agent Steps in SECURITY.md`) while removing redundant detail (`Closes #<issue>`, `Conventional Commit`, `openspec archive`, `Copilot`) and tightening prose in ASD-STE100.

## Rejected alternatives
- Removing rule titles or person-only exceptions: rejected because existing invariant tests require all 11 rule titles and every exception.
- Raising `CONST_AGENTS_MD_MAX_CHARS`: rejected because the cap bounds token usage in every generated repository.
