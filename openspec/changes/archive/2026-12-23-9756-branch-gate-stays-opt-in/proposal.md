# Proposal: #9756

## Why
The documents say that the branch gate is in trial and can become a step of every branch (#9756). The measured time is over the limit of a check, and the item records the decision not to run the series of 30 runs.

## What Changes
`CONTRIBUTING.md`, `docs/SDLC.md`, `k8s/README.md` and the skill `devops-pr-ci` say that the gate is optional and runs only when the owner asks. `k8s/README.md` gives the measured times in place of the steps of the series. No code and no manifest changes, so the change has no spec delta.

## Capabilities
None. WorkflowTemplate `branch-gate` runs as before.

## Impact
An agent does not wait for a trial that no one runs. The change fits one pull request.

## Feasibility
Four runs of the gate took 431, 496, 565 and 737 s, with a mean of 557 s. The limit is 300 s (AGENTS.md rule 5). The runs with no queue took 378, 421 and 736 s, so the queue is not the only cause.

## Existing Tool Considered
Argo Workflows runs the gate, and CI on GitHub stays the authority. No new tool is necessary.
