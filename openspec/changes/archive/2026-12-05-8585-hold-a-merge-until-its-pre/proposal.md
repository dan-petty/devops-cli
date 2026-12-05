# Proposal: #8585

## Why

A pull request merged while the plan it delivered named a live step that had not run: `dan-petty/homelab#957` merged at 01:37 UTC on 2026-12-05 with the section "Agent step before the merge" of its `tasks.md` unfinished, the move of the `local-path` volume of `llm-gateway-db` never ran, and the model gateway answered 503 from about 01:40 to 02:03 UTC (`dan-petty/homelab#963` reverted it, and #498 is open again). Nothing in the merge path reads that section. `devops pr check-readiness` counts the unticked checkboxes of an implement pull request alone (`task_boxes` at `src/devops_cli/roadmap/step_files.py:102`), so a step that a plan writes as a plain bullet is invisible to it, and no other code reads a `tasks.md` before a merge.

## What Changes

- A new module `src/devops_cli/roadmap/pre_merge.py` gives the gate as pure functions over the text of a `tasks.md`: `unfinished_pre_merge_steps(tasks_md)` returns each unfinished step of each section whose heading names a step before the merge, and `change_tasks_paths(files)` returns the `tasks.md` of each change folder that a pull request changes, the archived path where `openspec archive` moved the folder.
- The merge-readiness verdict gains the blocker kind `PRE_MERGE`. `assess_merge_readiness` adds one blocker for each change folder of the pull request whose `tasks.md` holds an unfinished step, and the blocker names each step. `devops pr check-readiness` then exits non-zero with the step named, `devops pr monitor` exits 2, and `devops pr ready` prints each step as a warning and marks the pull request ready, which is the "stays ready and unmerged with the step named" that the issue accepts. A plan pull request gets no such blocker, because it delivers nothing.
- The row `watch` of the Service holds the merge. For each open pull request of an item whose change holds an unfinished step before the merge, it turns off auto-merge when the pull request has it armed, and posts one comment that names each step, marked `<!-- devops roadmap pre_merge -->` and edited in place. It judges each head once, and it reads the gate again on each round while auto-merge is armed, because an armed auto-merge merges with no readiness command. A read that fails holds the pull request too, and the comment names the error.
- `src/devops_cli/github/client.py` gains `PullStatus.node_id`, `PullStatus.auto_merge` and `disable_auto_merge(pull_id)`, which sends the GraphQL mutation `disablePullRequestAutoMerge`; the row reads the node id and the auto-merge request of each open pull request, from its GraphQL query and from its REST fallback.
- `src/devops_cli/roadmap/stores/comment_registry.py` gains `CommentJob.PRE_MERGE`, with the marker `CONST_ROADMAP_PRE_MERGE_MARKER` in `src/devops_cli/config/constants.py`, so the row keeps one comment of that job on a pull request.
- `src/devops_cli/lang/en/messages.py` gains three messages: the blocker of an unfinished step, the blocker of a `tasks.md` that cannot be read, and the body of the comment that names each step.
- The delta of `pr-merge-readiness` ADDS three requirements: "The verdict names each unfinished step before the merge", "What counts as an unfinished step before the merge", and "A tasks.md that cannot be read blocks the verdict". The delta of `roadmap-watch-row` ADDS two: "The row turns off an armed auto-merge of a held pull request" and "The row keeps one comment that names each step".
- The change alters what a command prints and what the Service writes on a pull request, so it carries a delta.
- `docs/ROADMAP_WORKFLOW.md` states the rule at the gates, `docs/SDLC.md` states it beside the check-readiness rules of a delivery, and the group that adds the messages regenerates `docs/commands/pr.md` with `devops docs generate`.
- The change fits one pull request.

## Capabilities

### New Capabilities

None. The gate is a rule of the merge verdict and of the row `watch`, which the living specs already own.

### Modified Capabilities

- `pr-merge-readiness`: ADDS the requirements "The verdict names each unfinished step before the merge", "What counts as an unfinished step before the merge" and "A tasks.md that cannot be read blocks the verdict", so `devops pr check-readiness` names each unfinished step of the change of a pull request, `devops pr ready` warns of it and marks ready, and `devops pr monitor` exits 2.
- `roadmap-watch-row`: ADDS the requirements "The row turns off an armed auto-merge of a held pull request" and "The row keeps one comment that names each step", so the row turns off an armed auto-merge of a pull request whose step has not run and keeps one comment that names each step.

## Impact

- Code: `src/devops_cli/roadmap/pre_merge.py` (new), `src/devops_cli/github/merge_readiness.py`, `src/devops_cli/github/client.py`, `src/devops_cli/roadmap/watch_row.py`, `src/devops_cli/roadmap/stores/comment_registry.py`, `src/devops_cli/config/constants.py`, `src/devops_cli/lang/en/messages.py`.
- Tests: `tests/roadmap/test_roadmap_pre_merge.py` (new), `tests/github/test_merge_readiness.py`, `tests/roadmap/test_roadmap_watch_row.py`, `tests/roadmap/stores/test_job_comment_writer.py`.
- Documents: `docs/ROADMAP_WORKFLOW.md`, `docs/SDLC.md`, `docs/commands/pr.md` (generated).
- GitHub requests: one compare request and one contents request for each change folder of a pull request, once for each head that the row judges, and again on each round while the pull request has auto-merge armed. No new request for a pull request with no change folder, and none for a plan pull request.
- No new setting, no manifest, no dependency and no cluster change. The row writes a GraphQL mutation that GitHub already offers.
- The merge that caused the outage came from the merge path of `dan-petty/homelab`, which is no file of this repository (see Feasibility). The gate holds that merge where this repository can: the verdict that an actor asks before a merge, and the auto-merge that the row turns off. An agent that merges by hand without asking the verdict is out of reach of any code here.

## Feasibility

The premise was checked against this checkout at `openspec` 2.3.0, `uv` 0.13.13, Python 3.14.10 and the commits of `origin/main`.

- The issue states that the Service merged the pull request. This repository holds no code that merges a pull request or arms auto-merge for a roadmap pull request. `git grep -n "pr merge" -- src/` gives `src/devops_cli/core/passthrough.py:71`, where the verb `pr merge` is in `NEVER_WRAPPED`, and `src/devops_cli/github/onboard/routes.py:291-298` with `src/devops_cli/github/onboard/template_pr.py:443-461`, which arm auto-merge for the template pull request of `devops repos onboard` alone. `src/devops_cli/github/client.py` holds no merge request, and `docs/ROADMAP_WORKFLOW.md:264` states the rule: "Only a person passes a gate. No agent and no Service job merges a pull request."
- The merge of `dan-petty/homelab#957` therefore came from the merge path of `dan-petty/homelab`, which is no file of this repository: `docs/repos/onboard.md:100` says "In dan-petty/homelab, a second agent vets the pull request against its required checks and merges it." The refine design of the issue puts the gate "before the Service arms auto-merge"; the Service arms it nowhere. So the re-scope is: the gate goes in the one merge judgement that this repository makes, `assess_merge_readiness` of `src/devops_cli/github/merge_readiness.py`, which `devops pr check-readiness`, `devops pr ready` and `devops pr monitor` render, and in the one Service row that writes on a roadmap pull request, `watch` of `src/devops_cli/roadmap/watch_row.py`. The row cannot refuse an arming, so it turns the arming off.
- The plan of the item is a file that this repository can read. `read_draft` already reads the `tasks.md` of a change folder at the head of a pull request (`src/devops_cli/roadmap/implement/implement_pull.py:254-267` and `:329-333`), and `get_file_at(repo, path, head)` answers it, so the gate reads the same file with the same request.
- A pending step is no checkbox. `openspec/config.yaml:46` writes a check that only a person can run as a plain bullet starting "Pending a person:", and this repository's own plans write the shorter "Pending person:" form of it: `openspec/changes/4563-shared-github-budget/tasks.md:150` is one. So the gate must read the plain bullets of the section, and `task_boxes` cannot see them.
- The census of the set that the gate judges, over the change folders of this checkout, from a probe of the plan run:

  ```
  $ python3 -c 'import pathlib,re; f=sorted(pathlib.Path("openspec/changes").rglob("tasks.md")); h=re.compile(r"^#{1,6}\s+.*(?:before the merge|pre-merge)",re.I|re.M); print(len(f), sum(1 for p in f if h.search(p.read_text())))'
  2272 2
  ```

  2,272 `tasks.md` files: 9 in an active change folder and 2,263 in the archive. Two of them hold a heading that names a step before the merge, and each is decided:

  - `openspec/changes/archive/2026-10-29-1994-image-pins-resolve/tasks.md`, the group `## 1. The image pins resolve before the merge`: allowlisted, because every task of it is ticked, so it names no unfinished step and the gate holds nothing.
  - `openspec/changes/8585-hold-a-merge-until-its-pre/tasks.md`, the group `## 2. The verdict blocks on an unfinished step before the merge`: allowlisted, because a plan pull request is skipped by the gate, and because the pull request that closes this issue archives the folder with every task ticked, so the tree that this change lands holds no unfinished step there.

  The other 2,270 hold no such heading and are no member of the set. The set that the issue names is the plan of a pull request of each repository of `service.repos`; the tree of `dan-petty/homelab` is not in this checkout, so its count is unverified here.
- The match rule is narrow on purpose: a heading that holds the phrase `before the merge` or `pre-merge`, in either case, at any level. The census above counts each change folder whose `tasks.md` matches it.
- Not checked, because it needs a live pull request: that GitHub accepts the mutation `disablePullRequestAutoMerge` for a pull request of a repository of `service.repos`, and that the comment of the row reads well on the pull request of an item. The design gives both as a live check of the follow-up of the issue.

## Existing Tool Considered

The alternatives check of 2026-12-05 in the issue gives the verdict `none`, with its searches and the tools it considered: `@fission-ai/openspec`, `Fission-AI/OpenSpec` and `danger/danger-js`. It found only OpenSpec's own change validation, which reads a change in the checkout and not the plan of a pull request, and generic pull request rule engines such as Danger JS, which parse no OpenSpec section and arm no auto-merge. So this change builds the gate.

The written cost: about 60,000 tokens to build the gate, the hold and their tests, about 12,000 tokens a year to keep and fix, and about 4 hours of elapsed work. The refine design of the issue wrote 40,000 tokens, 10,000 tokens a year and 3 hours; this plan adds the Service hold and the auto-merge mutation, which that design also requires.

The change deletes no internal code: it adds a gate beside the checks that already run and keeps every path it judges.
