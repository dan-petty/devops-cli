# Design

## Context

A test of a deleted name was the proof that one change removed the name. After the merge of that change it has no fault to find. The specs kept the demand, so a later plan can ask for the same kind of test.

## Decisions

- **A test names a fault of the product.** The rule is in #12148. A test that only a correct change makes fail goes.
- **The spec follows the test.** A requirement that holds only the absence of a name, a source text or a copy of a list goes, with its reason and with the check that covers the need.
- **Behavior stays.** A requirement that also holds behavior keeps it. Its scenario states what a command, a job or a function does.
- **A requirement that loses a scenario gets a new name.** `openspec validate --strict` 2.4.2 refuses a MODIFIED block with one scenario less: "archive refuses to drop them". So the delta removes the old requirement and adds the new one.
- **Two listed tests came back after the review of this change.** `test_no_manual_detail_slices_in_src` finds a caller that cuts an error detail before `DevOpsCLIError` masks it. Such a cut can leave a part of a password that no pattern matches. `test_the_action_table_has_retry_classes_and_others` names the failure classes that start a new job of an agent. Each other test takes them from the same table, so a wrong entry passes them.
- **The grace of the pod covers the whole stop.** The old test compared the constant with 85. The new one adds the preStop sleep, the exit and the wait for the last scrape.
- **Eight changed tests are not on the list.** The work on the listed tests and the reviews found them:
  - `test_the_grace_of_the_router_pod_is_the_grace_that_the_stop_needs`
  - `test_a_config_file_that_still_names_a_removed_stage_setting_loads_the_defaults`
  - `test_the_row_is_a_status_lane_submit_after_implement_and_watch`
  - `test_an_intake_round_of_a_p0_item_records_only_its_own_success`
  - `test_shadow_mode_writes_decision_record_emits_shared_counter_and_joins_outcome`
  - `test_batch_and_scoped_intake_step_contract`
  - `test_the_prompts_and_the_documents_name_each_part_that_code_reads`
  - `test_the_split_minimum_is_in_the_reply_prompt_and_the_new_round_is_in_the_comment`
- **Limits of security stay.** The set of the token permissions, the denied patterns of the child environment and the routes of `devops repos onboard` keep their tests.

## Rejected alternatives

- **Delete the tests of the negative controls too.** Rejected for 3 tests. `test_invariant_detects_fixture_violations` and `test_the_walk_finds_a_command_with_no_scope` are the only proof that their scans can fail. `test_bootstrap_defines_fixture_or_hook_distinguishes_fixture_and_plain_modules` checks a helper that `tests/support/bootstrap.py:258` uses to register each support module.
- **Search for more names in each scan.** Rejected. `test_a_removed_limit_does_not_come_back` had a list of deleted constants, and the same limit with another name passed it.
- **Keep the specs and delete only the tests.** Rejected. A plan reads the specs, so the requirements would ask for the tests again.

## Risks / Trade-offs

- A deleted test can be the only test that runs a line of `src/`. The coverage floor `fail_under` of `pyproject.toml` and the comparison with `main` show such a line.
