# Tasks

## 1. Documents: the weekly decision routine

- [x] 1.1 Add one row for the weekly decision routine to the matrix of section 2 of `docs/ROUTINE_TASKS.md`, and add the section "Cadence F: Weekly Decision Routine" to section 3. The section gives the count of unrecorded decision claims, the gate, the filing with `devops roadmap intake`, the fixed claim line, the fixed owner decision line, the second-agent check, the update of `recorded_in`, the open decision conflicts, the planned items of curate and the conditional items of #4624.
  - Verification: `$ uv run devops docs check`
- [x] 1.2 Add one bullet for the decision routine to the section Agent Steps of `SECURITY.md`, with its command, limit, review and retry.
  - Verification: `$ uv run devops docs check`

## 2. Documents: verification of the new text

- [x] 2.1 Check that `docs/ROUTINE_TASKS.md` holds each fixed term of the issue: the two fixed forms, the claim count, the conflict terms, the curate terms, the conditional items terms, the counts command with its target issue, and the private and security rules.
  - Verification: `$ for t in "Claimed by an agent memory note of" "Owner decision " "unrecorded decision claims" "devops brain status" "open decision conflict" "valid_from" "possibly replaced" "brain-weekly" "curate" "devops roadmap intake" "Conditional items (not filed)" "brain_daily" "brain_weekly" "S3b" "devops roadmap eval grades --window 7d" "https://github.com/dan-petty/devops-cli/issues/4624" "private claim" "security claim"; do git grep -q -F -e "$t" docs/ROUTINE_TASKS.md || { echo "missing: $t"; exit 1; }; done`
- [x] 2.2 Run the invariant tests that read `docs/ROUTINE_TASKS.md` and `SECURITY.md`.
  - Verification: `$ uv run pytest -n 2 tests/core/test_docs_routine_tasks.py tests/invariants/test_agents_md.py tests/invariants/test_pr_lifecycle_docs.py`
- [x] 2.3 Check that the commands of the new text accept the options that the text names.
  - Verification: `$ for o in --title --body-file --source --confirm; do uv run devops roadmap intake --help | grep -q -e "$o" || { echo "missing: $o"; exit 1; }; done`

## Post-merge checks

- Pending an agent: on a workstation where `uv run devops brain gate --stdin --origin workstation --json` prints `"public_allowed": true`, run the backlog of the local memory notes with the steps of `docs/ROUTINE_TASKS.md` (Cadence F, backlog run). Back up the memory folder outside git, give each note one disposition, gate each draft, and file the first batch with `devops roadmap intake --title "<title>" --body-file <draft> --confirm` (at most 5 claims an item and 2 items a day). A second agent checks each draft against its note before each `--confirm`. The review agent posts one comment on #9688 with the census counts, the disposition counts and the filed item numbers, and no note text.
- Pending an agent: run `devops gh issue view <n> --json body --jq .body | grep -c "Claimed by an agent memory note"` on each filed item, and post each count (5 or fewer) in the same comment on #9688.
