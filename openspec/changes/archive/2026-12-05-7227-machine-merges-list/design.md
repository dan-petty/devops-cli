## Architecture
Place the authoritative three-item machine merge list under `#### Machine Merges` in `docs/SDLC.md` and point `AGENTS.md` line 21 to `docs/SDLC.md#machine-merges`. Keep every exception token checked by `tests/invariants/test_agents_md.py` unchanged inside `AGENTS.md`.

## Rejected alternatives
- **Put the full three-item machine merge list in `AGENTS.md`**: Rejected because `AGENTS.md` has only a few characters left under `CONST_AGENTS_MD_MAX_CHARS` (`tests/invariants/test_agents_md.py:137`).
- **Move the entire `**Only a person**` line out of `AGENTS.md`**: Rejected because `AGENTS.md` keeps the inline safety rules verified by `test_person_line_names_each_exception` (`tests/invariants/test_agents_md.py:468`).
