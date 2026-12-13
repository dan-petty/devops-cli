# Tasks

## 1. The urgency facts and the quote check (behavior)

- [ ] 1.1 Add a failing test in `tests/roadmap/intake/test_roadmap_intake_priority.py`: an agent-filed proposal holds a P0 fact whose quote is not in the title or body and a P1 fact whose quote is in the body. Intake refuses the P0 fact, records the refusal, sets `P1-High`, and the reason comment names the P1 quote and the refusal reason.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_priority.py -k quote`
- [ ] 1.2 Add a failing test in the same file: a fact with a criterion that is not a written key is refused and recorded, and a P0 fact with a quote in the body sets `P0-Critical`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_priority.py -k criterion`
- [ ] 1.3 Add a failing test in `tests/roadmap/intake/test_roadmap_intake_model_reply.py`: the reply schema requires `priority_facts`, and its `criterion` is an enum of the written keys.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_model_reply.py -k facts`
- [ ] 1.4 Add `ModelPriorityFact` and `ModelProposal.priority_facts` to `src/devops_cli/roadmap/intake/intake_model.py`, and make `proposal_schema` set `priority_facts` to a required list whose `criterion` is a `Literal` of the keys. Add `src/devops_cli/roadmap/intake/priority.py` with the criterion table, `check_facts` for the criterion and quote checks, and `compute_priority`. Make `validate_proposal` carry the facts into `Proposal`, and make `_priority` in `intake.py` compute the Priority from the passing facts. Add the refusal and cap messages to `src/devops_cli/lang/en/messages.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_priority.py tests/roadmap/intake/test_roadmap_intake_model_reply.py`

## 2. The blocker check, P0 parity and the cap (behavior)

- [ ] 2.0 Add a failing test in `tests/roadmap/refine/test_roadmap_refine_body_blocks.py`: `body_blocks` of a body with a Dependencies heading returns `[5161]` for `This item blocks #5161.`, `Blocks #5161.`, `#5161 needs this item.` and `#5161 is blocked by this item.`, and returns `[]` for `Depends on #5161.`, `Blocked by #5161.`, `None.`, a qualified reference of another repository, and a body with no Dependencies heading. Then add `body_blocks` to `src/devops_cli/roadmap/refine/refine.py` next to `body_dependencies`, with the shared section, sentence and reference helpers.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_body_blocks.py`
- [ ] 2.1 Add failing tests in `tests/roadmap/intake/test_roadmap_intake_priority.py`: (a) a P1 blocker fact whose body says `This item blocks #5161.` under a Dependencies heading, with the seeded store showing #5161 at `P1-High`, passes and the Priority is `P1-High`; (b) the same body with #5161 at `P2-Medium` is refused and the Priority is `P2-Medium`; (c) a P1 blocker fact whose body says `Depends on #5161.` with #5161 at `P1-High` is refused and the Priority is `P2-Medium`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_priority.py -k blocker`
- [ ] 2.2 Add a failing test in the same file: two agent-filed proposals both propose `P0-Critical`, one cites evidence that the store confirms and the other cites no evidence; the first gets `P0-Critical` and the second gets `P1-High`. Add a case where a model `P0-Critical` with no fact and no evidence gets `P1-High` with the cap reason. Add a case where an agent-filed proposal holds a passing P1 fact and cites evidence that the store confirms: it gets `P0-Critical`, the same as the evidence alone. Add a case where a model `P1-High` with no fact gets `P2-Medium` with the cap reason.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_priority.py -k evidence`
- [ ] 2.3 In `priority.py`, add the blocker check: read the blocked numbers with `body_blocks` and `own_blockers` (import them inside the function, because `refine.py` imports `intake.py` at module load), read each priority with `field_values` from `store.issues()`, and accept the fact only when that priority is the same as or higher. In `_priority`, apply the order of `design.md`: P0 fact, confirmed evidence, P1 fact, model P0 cap, model P1 cap, model P2 or P3. Rename `Subject.trusted` to `Subject.evidence_trusted`, true when `Subject.agent` is true or the author association is in `CONST_ROADMAP_TRUSTED_AUTHORS`, and use it in `_p0_refusal`. Keep `MESSAGES.roadmap.intake_why_untrusted`. Reword `MESSAGES.roadmap.intake_p0_granted` as `design.md` gives.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_priority.py -k "blocker or evidence"`
- [ ] 2.4 Change `REGRESSION` in `tests/support/roadmap_intake.py` to propose `P0-Critical` (it proposes `P1-High` and no fact, which design step 5 lowers to `P2-Medium`). Update `tests/roadmap/intake/test_roadmap_intake_evidence.py`: keep the outsider case (an item with no `source/agent` label, author `NONE`, a confirmed commit in the text, model `P0-Critical`) at `P1-High` with the `no write access` reason, and the invented-value case at `P1-High`. Add an agent case: an item with `source/agent` and a confirmed commit in the text gets `P0-Critical`, and a value that is not in the text still gets `P1-High`. Add a test that reads `MESSAGES.roadmap.intake_p0_granted` and finds no `trusted source`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_evidence.py`

- [ ] 2.5 Update the existing tests that the new rule changes, so no test fails for a reason the plan gives. In `test_roadmap_intake_evidence.py`: the test `test_evidence_the_entry_points_caller_attaches_is_trusted_and_the_source_is_kept` builds `NewCandidate(title="fix: claimed", body="Introduced by abc1234.")`, which an agent files by default (`Filer.AGENT`), with a confirmed commit in the text. Its `claimed` case now expects `P0-Critical`, and its docstring ("An agent's text earns no P0") says that confirmed evidence on an agent-filed item earns P0, as does evidence that its caller attached. In `test_roadmap_intake_agent_candidates.py` (`fix: outside`), `test_roadmap_intake_write_failures.py` (`feat: resumable`), `test_roadmap_intake_placement.py` (`feat: one`) and `test_roadmap_intake_reason_comment.py` (the `P1-High` proposals with no fact): a model `P1-High` with no fact now gives `P2-Medium` and a cap reason line, so give each proposal a passing P1 fact (`priority_facts` with a quote that is in the item text), or change the expected Priority to `P2-Medium` and the expected comment to the cap line. In `test_roadmap_intake_untrusted_text.py` (model `P0-Critical`, evidence not in the text): the expected Priority is `P1-High` and the comment holds the refusal text and the quoted reason; check that the text keeps its single `#740` count. Run the files that use `REGRESSION` (`test_roadmap_intake_dry_run.py`, `test_roadmap_intake_github_requests.py`, `test_roadmap_intake_sub_issues.py`, `test_roadmap_intake_write_failures.py`) and fix an expected Priority that the new `REGRESSION` changes.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake`

## 3. The reason comment (behavior)

- [ ] 3.1 Add a failing test in `tests/roadmap/intake/test_roadmap_intake_reason_comment.py`: a proposal with a refused P0 fact and a passing P1 fact posts a Priority line that names the P1 quote and the refusal reason and does not call the refused fact a CI failure. A model P0 lowered to `P2-Medium` with a refused fact posts the Priority line too. Add a test for a blocker fact: the body holds `This item blocks #5161.` under a Dependencies heading and the store shows #5161 at `P2-Medium`. The contract check of the existing test (no non-duplicate line repeats an `#N` of the body) holds on the Priority line, which shows `an issue` for each body `#N` in the quote and names no issue number in the refusal reason. Another test: a quote of a passing fact that holds a body `#N` shows `an issue` in its place.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_reason_comment.py -k priority`
- [ ] 3.2 Update `_priority` and `_reason_lines` in `src/devops_cli/roadmap/intake/intake.py` to compose the checked and refused reason (each quote shows `an issue` for each `#N` that the body holds, and no line holds a label value), and to write the Priority line when the proposal names a fact, when the model proposed P0 or P1 and code capped it, or when the final Priority is not P2. Add the checked and refused messages to `src/devops_cli/lang/en/messages.py`.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_reason_comment.py`

## 4. The model prompt (behavior)

- [ ] 4.1 Add a failing test in `tests/roadmap/intake/test_roadmap_intake_priority.py`: the intake system prompt holds the required-check definition, the production-job definition, the four counterexamples, and the statement that a manual after-merge check is not a CI failure.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_priority.py -k prompt`
- [ ] 4.2 Replace the priority block at `src/devops_cli/ai/tasks/roadmap_intake_system.md:23-41` with `priority_facts` and the fallback `priority`. Add the two exact definitions and the four counterexamples. Say that `priority` is `P2-Medium` or `P3-Low` when no fact holds.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_priority.py -k prompt`

## 5. The regression fixture and the evaluation (behavior)

- [ ] 5.1 Add a failing test in `tests/roadmap/test_roadmap_priority_eval.py`: `load_priority_cases` reads `src/devops_cli/roadmap/intake_priority_cases.json` with a Pydantic model that sets `extra="forbid"`, finds 17 cases, and finds each field of `design.md`. The test also reads the `about` text and finds the two repositories and the meaning of the corrected Priority.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_priority_eval.py -k load`
- [ ] 5.2 Add `src/devops_cli/roadmap/intake_priority_cases.json` with the 17 cases and the model replies of `design.md`. Read the 13 devops-cli cases from `/run/roadmap/work/github/issues/` when the snapshot is there, else from `dan-petty/devops-cli` with `devops gh issue view <number> --repo dan-petty/devops-cli --json title,body,labels`. Read the 4 homelab cases from `dan-petty/homelab` with the same command. Read each first `priority/*` label event with `devops gh api "repos/<owner>/<name>/issues/<number>/events" --jq '[.[] | select(.label.name // "" | startswith("priority/")) | [.event, .label.name, .created_at]]'`. Write the `about` text.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_priority_eval.py -k load`
- [ ] 5.3 Add a failing test in `tests/roadmap/test_roadmap_priority_eval.py`: the seeded roadmap answers `evidence_holds` from `confirmed_evidence` and `issues()` from `blocked_priorities`, and `evaluate_priorities` sets the corrected Priority for a case.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_priority_eval.py -k seeded`
- [ ] 5.4 Add `src/devops_cli/roadmap/priority_eval.py` with `PriorityCase`, `PriorityRoadmap`, `load_priority_cases`, `evaluate_priorities`, `render_priority_score` and `render_priority_dry_run`. Plan each case as a `NewCandidate` filed by an agent with `plan_intake`, use the `SameVector` embedder, and read the run Priority from the decision.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/test_roadmap_priority_eval.py`
- [ ] 5.5 Add a failing test in `tests/commands/test_roadmap_eval_intake.py`: `devops roadmap eval intake --priority` with `model_fake` replies for the 17 cases prints one line for each case with the case name, recorded, corrected and run Priority, prints the count of run priorities that equal the corrected Priority, exits 0, and prints `0 GitHub request(s)`. Assert the summary reports at least 13 of 17 and `P0-Critical` for #9468, #9478 and #9502.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_eval_intake.py -k priority`
- [ ] 5.6 Add the `--priority` option to `intake_cmd` in `src/devops_cli/commands/roadmap_eval_intake.py`, the help text `eval_intake_priority` to `src/devops_cli/lang/en/help.py`, and the evaluation messages to `src/devops_cli/lang/en/messages.py`. Edit the help text `eval_intake` in the same file so that it also says that `--priority` scores the Priority that intake sets for each case. Run the generator, `uv run devops docs generate`, and commit `docs/commands/roadmap.md`, the generated page that holds the section `devops roadmap eval intake`.
  - Verification: `$ uv run pytest -n 4 tests/commands/test_roadmap_eval_intake.py`

## 6. The documents and the module docstring (documents)

- [ ] 6.1 Correct the module docstring at `src/devops_cli/roadmap/intake/intake.py:40-52` and its Writes paragraph at `:63-65` (which says that the reason comment gives "the reason of a Priority other than P2-Medium or of a P0 decision on evidence"), and the docstring of `_reason_lines`: the model returns urgency facts and a fallback Priority, code checks each fact, confirmed evidence grants P0, and a model P0 without a checked fact or confirmed evidence caps at P1.
  - Verification: `$ ! git grep -n -e "from P1 to P3" -e "P0 needs evidence" -e "reason of a Priority other than P2-Medium" src/devops_cli/roadmap/intake/intake.py docs/roadmap/intake.md`
- [ ] 6.2 Update the Priority criteria section of `docs/roadmap/intake.md`: the fact rule, the priority order, the two exact definitions and the four counterexamples. Replace the sentence of the Priority criteria section that says that evidence "from a trusted author" can confirm P0 with the rule of `design.md` (an agent-filed item needs no trust test, any other item needs write access). Say that the reason comment names the checked and refused facts, and correct step 4 of "What intake writes" (`docs/roadmap/intake.md:27`), which says that the reason comment holds "the reason of a Priority other than P2-Medium or of a P0 decision on evidence": the comment also holds a checked or refused fact and a cap. Update the Jev section for a proposal with no urgency facts. Add the `roadmap-intake-priority` row to the "Where the rules are" table.
  - Verification: `$ uv run devops docs check`
- [ ] 6.3 Add a test in `tests/roadmap/intake/test_roadmap_intake_priority.py` that reads `docs/roadmap/intake.md` and finds the two definitions and the four counterexamples.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/intake/test_roadmap_intake_priority.py -k page`

## 7. Run the integration checks (checks)

- [ ] 7.1 Run the lint target of the repository.
  - Verification: `$ make lint`
- [ ] 7.2 Run the test files of the change together.
  - Verification: `$ uv run pytest -n 4 tests/roadmap/refine/test_roadmap_refine_body_blocks.py tests/roadmap/intake/test_roadmap_intake_priority.py tests/roadmap/intake/test_roadmap_intake_evidence.py tests/roadmap/intake/test_roadmap_intake_reason_comment.py tests/roadmap/intake/test_roadmap_intake_model_reply.py tests/roadmap/test_roadmap_priority_eval.py tests/commands/test_roadmap_eval_intake.py tests/roadmap/intake`. The directory `tests/roadmap/intake` holds the tests of task 2.5.
- [ ] 7.3 Check that the generated CLI reference is current.
  - Verification: `$ uv run devops docs generate --check`

## Workflow follow-up

- Pending an agent: after the release, run `uv run devops roadmap eval intake --priority` with the intake model of the release and post the result in one comment on the item; the result is at least 13 of 17 at the corrected priority and `P0-Critical` for #9468, #9478 and #9502.
- Archive the change with `uv run devops openspec archive 9557-intake-sets-too-high-a-priority` after every task is ticked.
- Pending a person: review the diff in tuicr (tuicr -r origin/main..HEAD).
