# Design: Record the owner decisions of agent memory notes

## Decisions

- **The routine lives in the routines manual.** `docs/ROUTINE_TASKS.md` gets one row in the matrix of section 2 (cadence `Process`, the cadence of the Standards Pass) and a new section "Cadence F: Weekly Decision Routine" in section 3. The existing test `tests/core/test_docs_routine_tasks.py` holds that the cadence letters follow in order, so `F` follows `E`. The matrix row links to the section.
- **The section gives the fixed forms and the filing steps.** It holds the fixed claim line `- [ ] Claimed by an agent memory note of YYYY-MM-DD. No GitHub record. The person who merges confirms or removes this line.` and the fixed owner decision line `Owner decision YYYY-MM-DD (#<item>): "<quote>"`. Both come from decision 9 of #9643 (`openspec/changes/archive/2026-12-13-9643-hosted-shared-project-brain/design.md`, section "Unrecorded decisions (S7)").
- **A claim leaves the machine only after the gate passes.** The result of `devops brain gate --stdin --origin workstation --json` has the keys `refused`, `private_rules`, `injection`, `action`, `security` and `public_allowed` (`GateResult.value` in `src/devops_cli/roadmap/brain_gate.py`). The section says to file a draft only when `refused` is null, `private_rules` is empty, `security` is false and `public_allowed` is true. `public_allowed` is false while the private rule file is missing or empty, and decision 8 of #9643 says that the gate then refuses public promotion.
- **A private claim stays local and a security claim is never filed.** The security class is always private (decision 8 of #9643). `SECURITY.md`, section Reporting a Vulnerability, keeps a vulnerability out of public issues.
- **The count command is named in plain text.** `devops brain status` does not exist on `main`. A code span of it fails `devops docs check`, which resolves each `devops` code span against the live command tree. The documents name it in plain text, with the issues that build it. A later pull request that builds the command changes the text to a code span.
- **The routine holds the conditional items of #4624.** Decisions 9 and 19 of #9643 give the weekly routine this duty, because no code reads the section "Conditional items (not filed)" of #4624. The section gives the counting command, the filing command with `--source`, and the State column update, so the next week does not file an item again.
- **The Agent Steps bullet copies the row of decision 9.** The row of the table "Agent steps" of decision 9 gives the command `devops roadmap intake`, the limit "5 claims an item, 2 items a day", the review "a second agent checks coverage and the drafts" and the retry 1.
- **The backlog run is a `Pending an agent:` bullet.** The run needs the local memory folder, a complete gate and a reader who keeps personal profile data local. This workstation has no private rule file, so the gate prints `public_allowed` false. A gate that passes is a mechanical test, and a note that holds personal profile data is not. So the run waits for an agent whose gate passes, with the second agent that checks each draft before each `devops roadmap intake --confirm`.

## Rejected alternatives

- **A new standalone document for the routine.** It would repeat the routine index and add no check. `AGENTS.md`, Where to look, sends "run a routine task or audit" to `docs/ROUTINE_TASKS.md`, and the Standards Pass row already puts each rule in one owning document.
- **File the claims with `devops gh issue create`.** It skips the intake judge and the labels that `devops roadmap intake` sets. `AGENTS.md`, Where to look, names `devops roadmap intake` for "file an issue".
- **Run the backlog now with the gate of this workstation.** `echo '<harmless text>' | uv run devops brain gate --stdin --origin workstation --json` prints `"public_allowed": false`. The gate says that no text may go public here, and no gate rule finds personal profile data in a note. A public issue would be the first place that a leak shows.
- **Write `devops brain status` in a code span.** The probe of `collect_markdown_argv_references` on that span reports `unknown command 'status' under 'devops brain'`, so `devops docs check` fails.
- **A test for the new text.** `docs/TESTING.md` holds that a change of documents only gets no test. `uv run devops docs check` and the invariant tests that read `docs/ROUTINE_TASKS.md` and `SECURITY.md` prove the text.

## Open questions

- The option of `devops brain update` that sets `recorded_in` is not built. The step "send an update" has no work until #9691 and the first push of #9696 give the brain a decision entry.
