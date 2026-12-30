# Design

## Context

A test of this group looks for a name that is gone, or compares a declaration with a copy in the test. The spec holds one more copy. A correct change then needs an edit of each copy, and no copy shows a fault of the product.

## Decisions

- **One question decides.** Name a fault of the product that makes the test fail. When there is none, the test goes. When one assert of a test answers the question, the test keeps that assert.
- **Two agents read each listed test.** One agent named the fault of each test. A second agent argued against each listed deletion.
- **A negative control stays.** It proves that a scan can fail. Without it, a scan that reads no file passes. `test_negative_control_detects_missing_format_option` in `tests/commands/test_cli_format_adoption.py` is an example.
- **A refusal with its own message stays.** `test_removed_ci_and_wait_print_by_design_hints` in `tests/commands/test_roadmap_step_usage_errors.py` reads the hint that a person gets for `devops pr wait`. The load of a config file with `ai.portkey_url` names the command that removes the key. A person needs each of these texts, and Click does not give them.
- **A value of an old record stays.** An old `profile.json` can hold a field that the profile no longer defines. The test of its load stays.
- **The spec changes with the test.** The rules for `specs` in `openspec/config.yaml` say that a test must be able to assert each scenario of the source code. A scenario that stays gives a later plan the reason to write the test again.
- **The default of a setting is stated by its effect.** The scenario of the Gitea branches compared two defaults with their literals. The new one states which branches a sync covers with the defaults. A new test proves it. The same is true for the order of the search providers: the Service sets only the address of its SearXNG, so the default order keeps its queries away from a public page.
- **The proof is the whole suite and its coverage.** The CI of the pull request runs each test. Its job `Tests & Coverage` applies the floors `fail_under` of `pyproject.toml`, which stay the same. The total is compared with the total of `main`. A lower total names product code that lost its only test, and that test comes back.

## Rejected alternatives

- **Correct the copies in the tests.** The count of the tools of each role changed in 111c9dbf2 and in 35b8712b4. Both changes were correct, and both had to edit the numbers in `tests/ai/mcp/test_mcp_roles.py`. The tests now compare the tools of a role with the registry. The tests of the names that a role must not hold stay in that file, because they are a limit of permission.
- **Delete the tests and keep the requirements.** The requirement "Four arm definitions" of `review-prompt-benchmark` names a deleted test in its scenario, so its command would find no test.
- **A MODIFIED requirement with fewer scenarios.** `openspec validate` 2.4.2 refuses it: "a MODIFIED requirement replaces the whole block, so archive refuses to drop them". So the change uses REMOVED and ADDED for these requirements.
- **One list of removed names with one test.** The list grows with each deletion, and the test still finds only what Click refuses.

## Risks / Trade-offs

- A deleted command can come back by mistake, and no test shows it. The generated command reference in `docs/commands/` shows each new command in the diff of its pull request.
- `tests/module_durations.json` still names the deleted test files until its next update. It gives the times for the split of the test shards.
