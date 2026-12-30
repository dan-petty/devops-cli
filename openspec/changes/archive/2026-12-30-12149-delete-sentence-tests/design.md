# Design

## Context

A test of this group reads a text or a declaration and compares it with a copy in the test. The spec holds a third copy. A correct change of the text then needs three edits, and no copy shows a fault of the product.

## Decisions

- **One question decides.** Name a fault of the product that makes the test fail. When there is none, the test goes. When one assert of a test answers the question, the test keeps that assert.
- **Two agents read each test.** One agent named the fault of each test. A second agent argued against each deletion.
- **A negative control stays.** It proves that a scan can fail. Without it, a scan that reads no file passes. `test_the_scan_reads_each_root_and_an_exception_hides_only_its_record` in `tests/invariants/test_adr_superseded_citations.py` is an example.
- **Limits of security and of permission stay.** The person-only line of `AGENTS.md` keeps its tests in `tests/invariants/test_agents_md.py`, because an agent reads the line as its permission.
- **The spec changes with the test.** The rules for `specs` in `openspec/config.yaml` say that a test must be able to assert each scenario of the source code. A scenario that stays gives a later plan the reason to write the test again.
- **A requirement on a prompt keeps the duty of the agent.** Its scenario states what the job or the agent does, and not that a test reads the file.
- **A text has one owner.** When another requirement holds the behavior of a metric, the requirement on the words of its description is removed. The Migration names the other requirement.
- **The proof is the whole suite and its coverage.** The CI of the pull request runs each test. Its job `Tests & Coverage` applies the floors `fail_under` of `pyproject.toml`, which stay the same. The total is compared with the total of `main`. A lower total names product code that lost its only test, and that test comes back.

## Rejected alternatives

- **Correct the texts in the tests.** The test of the description of `devops_cli_roadmap_stalled_items` at 5d7fbf06c holds four phrases, and three of them name the issue that added them (#10047, #10259, #11685). Each new rule of the gauge needed one more phrase, and the gauge has its own tests in `tests/github/test_github_metrics.py`.
- **Delete the tests and keep the requirements.** The requirement "A regression test holds the implement prompt rules" of `roadmap-implement-runner` exists only to demand a test of sentences. The next plan on that prompt would write the test again.
- **A MODIFIED requirement with fewer scenarios.** `openspec validate` 2.4.2 refuses it: "a MODIFIED requirement replaces the whole block, so archive refuses to drop them". So the change uses REMOVED and ADDED for these requirements.
- **A test that reads the prompt through a model.** A model reply is not the same in each run, and `docs/TESTING.md` lets no test reach a network. A run of the job on a real case checks a prompt.

## Risks / Trade-offs

- A document can lose a sentence that a reader needs, and no test shows it. The review of the pull request reads the document.
- `tests/module_durations.json` still names the deleted test files until its next update. It gives the times for the split of the test shards.
