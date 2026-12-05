# Proposal: #8534

## Why

ADR 0008 is the plan of step 1 of #1535, and its body contradicts the cluster (#8534). It pins chart 2.0.13 and app v4.1.5, and dan-petty/homelab holds other pins. It runs the Workflows in namespace `argo-workflows`, and the controller now manages namespace `devops` (#4566). Its environment files moved to dan-petty/homelab (#7290), and WorkflowTemplate `devops-cli-noop` replaces `devops-cli-version` (#4566, #8462). The rules that stay in force are in four Status History lines and in an amendment of the superseded ADR 0021. No record in force writes them in one place. Its options do not use the endings of `docs/adr/README.md`. No record says how the project leaves Argo Workflows (#5427).

`docs/adr/README.md` says that when the body of a record contradicts the code, the next change supersedes the record.

## What Changes

- Add ADR 0052 in the MADR 4 form with `kind: tool`, `status: accepted`, `issue: 8534`, `tracker: 5233`, `supersedes: ["0008"]` and the `body-hash` of its body. It writes again each rule and each rejected option of ADR 0008 that stays in force, gives each value to the environment repository, and has the section `## Leaving the Tool` with the labels `Interface:`, `Revisit when:` and `Exit cost:`. It names #8539 as the follow-up that adds the Argo checks. The text is the draft of the comment of #8534 with the lane corrections of the body: it has no Status History section, and it has `kind: tool`.
- Set `status: superseded` and `superseded-by: ["0052"]` on ADR 0008, and add its line `Superseded by ADR 0052.`. Its body hash does not change.
- Move the citations of ADR 0008 to ADR 0052 in `docs/SERVICE_PATTERNS.md` (WK2, TL1) and `docs/roadmap/jobs.md`. WK2 states that Argo mutexes hold the locks, because ADR 0052 gives the replicas to the environment.
- Change the synthetic ADR 8 of `tests/roadmap/test_roadmap_alternatives.py` and `tests/roadmap/test_brain_digest.py` to numbers 9001 and 9002, which no record holds. A synthetic number never moves at the next supersede, and `tests/invariants/test_adr_superseded_citations.py` finds no citation of a superseded record.
- In `tests/roadmap/test_roadmap_adr.py`, the census case `apscheduler` reads ADR 0052, a new case `adr-0049-argo-events` reads ADR 0049, and the two cases that replay the real record read ADR 0052.
- Write the new count and total in the comment of `CONST_ROADMAP_ALTERNATIVES_MAX_ADR_TOKENS`: 34 records in force hold 10122 tokens. The cap of 11300 keeps a margin of 1178 tokens, so the cap does not change.
- `devops docs generate` writes the index of `docs/adr/README.md`.
- Four requirements of `roadmap-alternatives` and `project-brain` change the numbers of their scenarios. This is a spec delta because the scenarios name the ADR that tests replay.

The change fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-alternatives/verdicts`: the requirements "The model proposes rejected and the job confirms it" and "The job drops a rejection that it cannot confirm".
- `roadmap-alternatives/adr`: the requirement "The request holds the decisions of the ADRs".
- `project-brain/digest`: the requirement "The digest holds the ADR status of a tool".

## Impact

- The alternatives check reads ADR 0052 in place of ADR 0008. The hash of the decisions changes one time, so each checked item becomes due again.
- No code path, manifest or setting changes. The only line of `src/` that changes is a comment.
- The entry of ADR 0052 has 263 tokens, and the entry of ADR 0008 had 413. The records in force send 150 tokens less to the check.

## Feasibility

- On origin/main, ADR 0008 has `status: accepted`, `git grep -n "chart 2.0.13\|argo-workflows"` of its body shows the pins and the namespace that the issue lists, and `k8s/devops` holds the WorkflowTemplate `devops-cli-noop` and no `devops-cli-version`.
- Before the change, `test_adrs_in_force_keep_headroom_and_matching_constant_comment` reads 34 records and 10272 tokens. With ADR 0052 in force and ADR 0008 out, it reads 34 records and 10122 tokens, a margin of 1178 under 11300.
- `_body_words` counts 905 words in the body of ADR 0052. The limit is 1,000.
- `rejects` of `src/devops_cli/roadmap/adr.py` refuses APScheduler and DBOS Transact for ADR 0052, refuses Argo Events for ADR 0049, and does not refuse valkey for ADR 0052.
- The record names 9 Argo objects of `k8s/devops`: `git grep -l -E "^kind: (CronWorkflow|WorkflowTemplate)$" -- k8s/devops` lists 9 files.

## Existing Tool Considered

The record uses the MADR 4 form that `docs/adr/README.md` sets, and `uv run devops docs generate` writes its index row. The existing tests check the front matter, the body hash, the length limits, the token margin and the citations. The change builds no code, and it deletes no internal code.
