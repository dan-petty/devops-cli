# Design

## Decisions

- The rule is a question, not a list of patterns: which fault of the product makes this test fail? `docs/TESTING.md` holds the list only as examples.
- The rule goes to each place where a plan starts or is judged: `openspec/config.yaml`, two prompts of writers, five prompts of reviewers and the prompt that implements a plan. A rule in one place loses against a reviewer that asks for the test.
- An empty test in a plan is `blocking` in the confirm run. That run drops each `minor` statement, so a lower severity lets the plan pass.
- In refine, the finding is advice. `roadmap_stage_verify.md` reports a criterion that asks for an empty test as `contrived_test`, and only the three types of `JUDGE_OPEN_TYPES` refuse a proposal there. The writer of refine asks for no such test, the agent that writes the plan leaves such a test out, and the review of the plan refuses it. A trial with two proposals approved both. The reviewer named the test for the absence of a constant, with the right reason. It did not name the test of a prompt sentence. So refine does not hold the rule.
- The lists of the reviewers also name the tests that stay, because a fake and a guard of the test floor are helpers that only tests use. A reviewer that reads no file cannot see the list of `docs/TESTING.md`.

## Rejected alternatives

- A prompt that tells the reviewer to name the fault for each test, one at a time. It named the empty tests in 11 of 12 runs, against 9 of 12 with the present text. But on two good plans, it called tests of a behavior that must stay the same empty in 3 of 4 runs. The present text did this in no run.
- A sentence in the confirm prompt that a statement on a missing test of these kinds is `false`. On the same statements, the request for one more check of a prompt sentence stayed `blocking`, so the sentence did not help. One other answer changed: a correct statement about two copied counts became `false`.
- A gate that finds such tests. A scan of the syntax tree on 2026-12-30 gave 44 candidates that read Python source, and 26 of them stay, because they use the source only as input. `docs/TESTING.md` also says that a check that no standard tool expresses is not built (#8041).
- Mutation testing in CI. It needs a run of the tests for each mutant, and the suite holds more than 21,000 tests.
