# Design

## Context

A test of a deleted name was the proof that one change removed the name. After the merge of that change it has no fault to find. The specs kept the demand, so a later plan can ask for the same kind of test.

## Decisions

- **A test names a fault of the product.** The rule is in #12148. A test that only a correct change makes fail goes.
- **The spec follows the test.** A requirement that holds only the absence of a name, a source text or a copy of a list goes, with its reason and with the check that covers the need.
- **Behavior stays.** A requirement that also holds behavior keeps it. Its scenario states what a command, a job or a function does.
- **A requirement that loses a scenario gets a new name.** `openspec validate --strict` 2.4.2 refuses a MODIFIED block with one scenario less: "archive refuses to drop them". So the delta removes the old requirement and adds the new one.
- **Limits of security stay.** The set of the token permissions, the denied patterns of the child environment and the routes of `devops repos onboard` keep their tests.

## Rejected alternatives

- **Delete the tests of the negative controls too.** Rejected for 3 tests. `test_invariant_detects_fixture_violations` and `test_the_walk_finds_a_command_with_no_scope` are the only proof that their scans can fail. `test_bootstrap_defines_fixture_or_hook_distinguishes_fixture_and_plain_modules` checks a helper that `tests/support/bootstrap.py:258` uses to register each support module.
- **Search for more names in each scan.** Rejected. `test_a_removed_limit_does_not_come_back` had a list of deleted constants, and the same limit with another name passed it.
- **Keep the specs and delete only the tests.** Rejected. A plan reads the specs, so the requirements would ask for the tests again.

## Risks / Trade-offs

- A deleted test can be the only test that runs a line of `src/`. The coverage floor `fail_under` of `pyproject.toml` and the comparison with `main` show such a line.
