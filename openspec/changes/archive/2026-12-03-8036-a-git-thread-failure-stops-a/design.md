# Design

## Decisions

- **Give a failed thread or process start of a local command the class `ci_infra`.**: A host thread limit is no error of the project, and `docs/CLUSTER.md:52:an error that is no error of the project is` gives `ci_infra` to that case. `ci_infra` already holds the action `retry` in `ACTION_BY_CLASS`, so the class list and the action table stay as they are.
- **Put the new rule before the provider rule of `_CAUSE_RULES` and after the parser rule.**: The text of the git failure holds `temporarily unavailable`, which the provider rule matches, and the first matching rule wins: `src/devops_cli/roadmap/failure.py:342:temporarily unavailable`.
- **Hold the wordings of the stop comments of #4654 as well.**: The stop comments hold `OS can't spawn worker thread` (Rust), `RuntimeError: can't start new thread` (Python) and `unable to create thread` (git), and a C program gives `pthread_create`. The rule holds each of them.
- **Hold `fork failed` as well as `cannot fork` in the rule.**: The scenario and the case of group 1 assert the text `git add -A failed: fork failed: Resource temporarily unavailable`, and the rule must match each text that it asserts.
- **Match the wordings of a failed local start and not the bare words `Resource temporarily unavailable`.**: The provider rule holds those words, and a model provider fault that holds them must keep the class `provider`: `src/devops_cli/roadmap/failure.py:342:temporarily unavailable`.
- **Give the class with a rule of the classifier and no model call.**: ADR 0019 pilot 2 measured no go on the failure-class tail: `docs/adr/0019-a-decision-step-asks-jev-short-closed-questions-about-evidence-that-tools-extract.md:69:a rule beats a model call on a tail of this size`.
- **Leave the cause of the runner thread limit to the item #8054 and write no code for it here.**: The cause lives in the live runner host and its manifest, and the plan run reads no cluster, so this change can prove no change of the host.

## Rejected alternatives

- **Give the stop the class `provider`.**: The provider row of the failure table names a model provider and no host limit: `docs/ROADMAP_WORKFLOW.md:218:The model provider answered with an error or did not answer`.
- **Give the stop the class `test`.**: No test program ran, and the `test` row names a failed test: `docs/ROADMAP_WORKFLOW.md:220:A test failed`.
- **Put the rule after the provider rule.**: The provider rule holds `temporarily unavailable` and the first matching rule wins: `src/devops_cli/roadmap/failure.py:342:temporarily unavailable`.
- **Let a model call at a decision point give the class.**: ADR 0019 pilot 2 measured no go on the failure-class tail: `docs/adr/0019-a-decision-step-asks-jev-short-closed-questions-about-evidence-that-tools-extract.md:50:Pilot 2, no go: a rule fixes it (#4390)`.
- **Raise the thread limit of the runner in this change.**: The refine block of the issue moves that cause to #8054, and this plan reads no cluster, so it can prove no change of the runner host.
- **Match the bare words `Resource temporarily unavailable` as the new rule.**: The provider rule holds those words, so the provider scenario would return `ci_infra`: `src/devops_cli/roadmap/failure.py:342:temporarily unavailable`.
