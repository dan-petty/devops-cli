# Proposal: refuse a test that finds no fault

## Why

The owner asked on 2026-12-30 to delete the tests that find no fault of the product (#12148). A clean-up of 2026-11-25 (#7249) already deleted such tests, and most of the present ones are newer. The rules of the plans asked for them again.

## What Changes

- `docs/TESTING.md` asks for the fault of the product before a test is written. It lists the kinds to refuse with the check to use instead, and the tests that look the same but stay.
- `openspec/config.yaml` lets a removal and a change of a document have no scenario for a test.
- The prompts that write criteria and plans ask for no such test. The prompts that review a proposal and a plan report one as a defect. The prompt that implements a plan lets the agent delete such a test when it fails, and update no copy.
- The snapshot of `roadmap_stage_coder.md` goes, with its test. It was a copy of the file, so each correct change of the prompt failed it. A new test gives the verdict lines and the sample line of the prompt to the code that reads them.
- The change edits documents, a planning rule and prompts, so it has no spec delta. It fits one pull request.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

None.

## Impact

- The next plans of the Service, and each plan that an agent writes from `openspec/config.yaml`.
- #12149, #12150 and #12151 delete the present tests of these kinds. #12149 also removes two requirements that ask for a test of each prompt rule, in `roadmap-stage/phases` and `roadmap-implement-runner`.

## Feasibility

- `openspec/config.yaml` said: "Write each scenario of the source code so that a test under tests/ can assert it offline." It had no exception for a removal, so a plan that removed a name wrote a scenario for its absence.
- `src/devops_cli/ai/tasks/roadmap_stage_verify.md` reported `spec_delta_wrong` for a scenario "where no test can assert any part of its THEN". `src/devops_cli/roadmap/refine/refine_judge.py` runs this prompt on each proposal of refine that is ready for a review.
- A replay of the present defect review on the archived plan of #11619 gave `needs_fix`, because the plan "adds no test that the prompt permits a decided value". The review asked for a test of a prompt sentence.

## Existing Tool Considered

Mutation testing (mutmut, cosmic-ray) finds a test that kills no mutant. A run over more than 21,000 tests takes hours, so it does not fit a check. The change builds no code.
