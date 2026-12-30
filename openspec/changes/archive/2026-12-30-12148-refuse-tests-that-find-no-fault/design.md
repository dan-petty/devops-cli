# Design

## Decisions

- The rule is a question, not a list of patterns: which fault of the product makes this test fail? `docs/TESTING.md` holds the list only as examples.
- The rule goes to each place where a plan starts or is judged: `openspec/config.yaml`, two prompts of writers and five prompts of reviewers. A rule in one place loses against a reviewer that asks for the test.
- An empty test in a plan is `blocking` in the confirm run. That run drops each `minor` statement, so a lower severity lets the plan pass.

## Rejected alternatives

- A gate that finds such tests. A scan of the syntax tree on 2026-12-30 gave 44 candidates that read Python source, and 26 of them stay, because they use the source only as input. `docs/TESTING.md` also says that a check that no standard tool expresses is not built (#8041).
- Mutation testing in CI. It needs a run of the tests for each mutant, and the suite holds more than 21,000 tests.
