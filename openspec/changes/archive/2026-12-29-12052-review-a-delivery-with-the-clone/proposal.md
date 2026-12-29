# Proposal: #12052

## Why

The review of a delivery misses defects that a person or an agent repairs later, and it names the defects of one head in different rounds. Of the 91 Service pull requests of 2026-12-24 to 2026-12-28 with a clean verdict, 27 got a later repair by a person or an agent. 54 of the 116 reviewed pull requests needed more than one round, and 33 needed three or more.

- #12052: the reviewer of defects reads only the diff. It cannot see a caller, a guard or a test outside the diff.
- #12053: its prompt asks for a verdict and one place, so a defect of the first head is often named only in a later round. The change `12053-name-each-defect-in-the-first-review` holds that part.

The two issues change the same prompt and the same module, so one pull request closes both.

## What Changes

- For a delivery, the phase `agent` of the review Job asks the reviewer of defects in two runs that read the clone at the judged head with `search_code`, `list_files` and `read_file`. The new prompt `roadmap_review_delivery.md` asks for each defect. One reply holds the defects of both runs.
- The confirm run, which only a plan had, now also decides the statements of a delivery, with the new prompt `roadmap_review_confirm_delivery.md`.
- The reviewer of the issue does not change. It reads the diff only. The review of a plan does not change.
- A call without `--phase` has no clone and does not change.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `roadmap-pr-review`: one added requirement for the two runs. Seven modified requirements, three of them with a new name, because the confirm run, the budget and the failure rules now apply to a delivery too.

## Impact

Affected code: `src/devops_cli/roadmap/steps/review_confirm.py`, `src/devops_cli/roadmap/steps/review_phases.py`, two prompts in `src/devops_cli/ai/tasks/`, and two constants with a new name in `src/devops_cli/config/constants.py`. No new setting, dependency or manifest.

One review of a delivery costs about $0.10 and not $0.02, and takes about 12 minutes and not 5, from the medians of the trial. The longest runs of the trial add up to about 30 minutes, and the Job deadline is 55 minutes.

## Feasibility

**Premise verdict:** holds

- `agent_phase` in `src/devops_cli/roadmap/steps/review_phases.py` calls the runs with tools only for `PullKind.PLAN`. The requirement "A search with read tools finds the texts that a plan leaves opposite" said that a pull request with code gets no confirm run.
- The prepare phase clones the repository for a delivery too, so the agent container already holds the files.
- The trial of the design measured the change on 23 heads of merged Service pull requests with 16 known blocking defects.

## Existing Tool Considered

The change adds no tool. It reuses `investigate` and `InvestigationTools` on Pydantic AI, which the review of a plan uses. The review step, its verdict and its labels exist, and this change gives one of its calls the tools that another call has. PR-Agent (Qodo) is the open tool nearest to the need. This change did not measure it. It would replace the full step, with an adapter for the verdict, the labels and the rounds. The change costs about 6,000 tokens of code, prompts and tests. It deletes no internal code.
