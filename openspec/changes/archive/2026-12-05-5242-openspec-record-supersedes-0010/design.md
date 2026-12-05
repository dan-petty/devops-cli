# Design

## Decisions

- **One record writes the rules again.** The alternatives check does not read a superseded record, so ADR 0053 holds each rule and each rejected option of ADR 0010 that stays in force. The trial, the cutover plan and the rules that are no longer true stay in ADR 0010, which is the history.
- **`kind: tool`.** The record picks a tool, so it sets `kind: tool` and has the section `Leaving the Tool` with the labels `Interface:`, `Revisit when:` and `Exit cost:`. The record sets the key at its creation, because an accepted record cannot get the key later.
- **The gate is not in the record.** #8042 deleted `devops openspec check`, so the record lists no Bad consequence for it. The record rejects a custom plan gate as an option, because only `openspec validate` checks a plan (owner, 2026-12-01).
- **Cite #1753 for a measurement of the trial.** The comment in `defaults.py` and the comment in `test_openspec_scaffold.py` state a measurement of ADR 0010. ADR 0053 does not hold that measurement, so these comments cite the issue of the trial.
- **ADR 0012 and ADR 0050 keep their links to ADR 0010.** Their bodies are frozen, and the file of ADR 0010 stays.
- **The spec `adr-rumdl-hook` keeps its path.** The file of ADR 0010 stays a test input of that hook.
- **The synthetic records of the tests stay.** `tests/roadmap/test_roadmap_adr.py` and the synthetic `Adr(10, ...)` of `tests/roadmap/test_roadmap_alternatives_project_facts.py` use number 10 as test data. The comment of the second names no record.

## Rejected alternatives

- **Amend ADR 0010.** The README forbids an amendment of a superseded record, and the body of ADR 0010 contradicts the code.
- **Cut ADR 0010 in place.** The body of an accepted record does not change.
