# Design

## Decisions

1. **Select `verified_by` from `is_agent_caller()` in `adjudication._record_verdict`**: Records `CONST_VERIFIED_BY_AGENT` when `is_agent_caller()` returns true and `CONST_VERIFIED_BY_HUMAN` when false, preserving `None` for resets to `UNVERIFIED`.
2. **Amend ADR `0053` in `## Status History` rather than editing its frozen body or amending superseded ADR `0005`**: Preserves `body-hash` of ADR `0053` and obeys `docs/adr/README.md` (`0005` is superseded).
3. **Pass `person_caller` explicitly in existing adjudication tests asserting `"human"` and test both `agent_caller` and `person_caller`**: Ensures tests pass identically whether run by a person or inside an agent shell where `AI_AGENT` is set.
4. **Update `docs/SELF_IMPROVEMENT.md` and `CONTEXT.md` alongside ADR `0053`**: Documents that agent verdicts (even after a second agent check) count in neither tier of review history or feedback export and only human verdicts serve as ground truth.

## Rejected alternatives

- **Count `agent` verdicts in the judged tier of `history.py`**: Rejected because `history.py:148` intentionally excludes `CONST_VERIFIED_BY_AGENT` and `exporter.py:203` requires `CONST_VERIFIED_BY_HUMAN`.
- **Promote a second agent check to `human`**: Rejected because mixing agent and person labels corrupts ground-truth evaluation.
- **Edit superseded ADR `0005`**: Rejected because `docs/adr/README.md` forbids amending superseded records; ADR `0053` is the active record.
