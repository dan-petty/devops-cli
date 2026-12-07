# Tasks

## 1. Behavior

Kind: behavior.

- [x] 1.1 Write failing tests in `tests/tf/test_converge.py` for `tf/github/dan-petty-private` checkout preflight, Run 1 plan-and-stop with SHA-256, Run 2 apply on matching SHA-256, refusal when saved plan differs, and `--dry-run`
  - Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`
- [x] 1.2 Implement `tf/github/dan-petty-private` and saved-plan review gate in `constants.py`, `converge.py`, `commands/tf.py`, and `lang/en/`
  - Verification: `$ uv run pytest -n 4 tests/tf/test_converge.py`

## 2. Documents

Kind: other.

- [x] 2.1 Regenerate CLI docs and update ADR 0046 Status History, `SECURITY.md`, and `AGENTS.md` to name `tf/github/dan-petty-private` and its saved-plan gate
  - Verification: `$ uv run devops docs check && uv run pytest -n 0 tests/invariants/test_agents_md.py tests/invariants/test_adr_records.py`

Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
