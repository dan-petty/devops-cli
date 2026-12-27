# Proposal: #11925

## Why

The package ships `src/devops_cli/roadmap/intake_priority_cases.json` with the 17 cases of `devops roadmap eval intake --priority` (#9557). 13 cases are issues of this repository, so a reader can open the issue and compare the case with it. The other 4 cases have no public source, so a reader cannot check them. Each case should be one that every reader of the package can check (#11925).

## What Changes

- Four invented cases about a made-up platform replace these 4 cases. Each one has the form of an agent-filed item. It keeps the model priority, the recorded priority, the corrected priority, the criterion of each fact and the kind of evidence. So it tests the same rule.
- The repository of an invented case is `example/platform`. The report and the dry run print this name for each case, so a reader sees there which cases are invented. This output is observable, so the change has a spec delta.
- The `about` text of the file, the spec and `docs/roadmap/intake.md` say which cases are invented. The page also names the rule of each one.
- The 13 cases of devops-cli, the pass bar, the prompt and the code of intake do not change.

## Capabilities

- Modified: `roadmap-intake-priority`. Four requirements about the fixture change, and one new requirement says which cases the fixture can hold.

## Impact

- `devops roadmap eval intake --priority` and its dry run print `example/platform#101` to `example/platform#104`.
- With a telemetry collector, an evaluation sends the step times of these cases with the `repo` value `example/platform`. `devops roadmap eval intake` sends `example/roadmap` in the same way.
- A result from before this change says nothing about the 4 new cases. An agent runs the evaluation again after the merge.
- The change fits one pull request.

## Feasibility

Checked on 2026-12-27 with this change on `main` at 25e9fd4c8:

- The title of each of the 13 devops-cli cases is the title of its public issue.
- `plan_intake` with the recorded model reply gives each new case the priority of the case that it replaces. The checked criterion and the answer about the evidence are the same too.
- A model reply with the mistake that an invented case guards against gives its recorded priority, and the evaluation prints `MISS`.
- `plan_intake` uses the repository name of a case in a source link and in the error text of a missing labels file. A case has no source, and its labels come from the checkout. The name is also the `repo` label of `devops_cli_roadmap_step_seconds`.

The evaluation with the intake model did not run, because it needs the gateway. It is a step after the merge in [tasks.md](tasks.md).

## Existing Tool Considered

`pydantic_evals` runs and scores the cases, as before. Its `generate_dataset` writes cases with a model. A reader must then compare each case with its rule, which is most of the work for 4 texts. No new tool is necessary, and the change deletes no code.
