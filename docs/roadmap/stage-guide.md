# Guide text of the stage plan

This page holds the guide text that arm B of `devops roadmap eval stage` adds to the planner input (#5501). Arm A is the planner input of the job with no guide text. The eval compares the two arms, so the planner reads this text as input and not as a comment in a scaffolded file. A person writes this text from the documents of the project and does not read the golden cases. The text must not depend on one case.

Read the whole page as the form of one plan. Each section below gives the form of one file of the change folder.

## proposal.md

- Write the sections `Why`, `What Changes`, `Capabilities`, `Impact`, `Feasibility` and `Existing Tool Considered`, in this order.
- `Why` states the problem of the issue in short sentences, with one idea in each sentence.
- `What Changes` lists the final behavior after the merge. It states no step of a transition and no shim.
- `Feasibility` says how each premise of the issue was checked, with the command or the path that shows it. It writes `not checked` for a premise that the run did not check.
- `Existing Tool Considered` names the open, maintained tool or library that covers the need.
- Name the ADRs and the standards that the scope labels of the issue point to, such as the ADR of the subsystem and the document that owns its rules.
- Write the acceptance criteria as measurable statements. Each criterion names the command or the check that proves it.

## tasks.md

- Group the work by step. Each group has a heading `## n. <name>` and a line `Kind: <kind>.` under it.
- A group of the kind `behavior` has the task `n.1` that writes the failing test and the task `n.2` that writes the code. The test comes first and fails on the base.
- A group of another kind has no test. Its task names the command that proves the change.
- Each task has a line `Verification:` with one command that can run again and gives the same answer.
- Keep each group small. A group changes at most five files.

## design.md

- Record each decision under `Decisions`, with its reason.
- Record each rejected alternative under `Rejected alternatives`, with the evidence that rejected it: a path, a command output or a number.
- Write the rule 3 cost line: when the change builds code in place of an open tool, give the cost in tokens and in time. When an open tool covers the need, name the tool.

## The spec delta

- Write each requirement as `### Requirement: <name>`. The text of a requirement has the word SHALL or MUST in capitals.
- Write at least one scenario for each requirement, as `#### Scenario: <name>` with a `WHEN` line and a `THEN` line.
- A scenario states a behavior that a consumer can observe. It names a command, an option or a message, and never a private function.
- A scenario of a manifest, a workflow or a config file names the validator command or the live check that proves it. A test that reads the file is no proof.
- A change that alters no observable behavior has no spec delta.
