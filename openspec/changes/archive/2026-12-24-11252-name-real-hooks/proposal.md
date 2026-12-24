# Proposal: #11252

## Why
The refine prompt of #11252 gives `pre-commit run kubeconform` and `pre-commit run actionlint` as examples of a proof command to each repository. Only devops-cli has these hooks. In a different repository, the form check `unrunnable_command` refuses a criterion that copies an example, and the item uses one of its 3 tries.

## What Changes
- The request of the proposal step and the request of the investigation hold `precommit_hooks`: each hook of the `.pre-commit-config.yaml` of the commit, with its `id` and its `stages`.
- `roadmap_refine_reply.md` tells the model to take a hook from this list, and when to add `--hook-stage <stage>`. It names no hook and no live check of one repository.
- When no hook fits, or the list is empty, the prompt asks for a different command that the documents of the repository name, or for a read-only command that shows the live state.
- The prompt puts `uv run` in front of a command only when the issue or the documents of the repository do.

## Capabilities
- `roadmap-refine/proposal`: the request lists the hooks that the form check reads.

## Impact
The model and the form check use the same hooks, so a hook that the model takes from the list passes the check. The list adds about 1,200 tokens to a request for devops-cli (45 hooks) and about 400 tokens for homelab (19 hooks). The form check and the rules of the next step stay the same. The change fits one pull request.

## Feasibility
- `precommit_hook_stages` read the configs of `origin/main` on 2026-12-24. devops-cli has `kubeconform` and `actionlint`, in the stage `manual`. homelab, danielpetty.com and github-workflows have no such hook.
- Before the change, the new test failed: the check refused the 2 hooks in the instructions of the two steps for a repository with no config.
- `refine_judge.py` sends the task `roadmap_review_defects.md`, which has no reply text and no hook name. No other `roadmap_*.md` task names a hook or a check command of one repository.
- Preview rounds with the model of the Service on 2026-12-24 wrote nothing to GitHub. They gave 5 proposals with criteria: 1 in danielpetty.com, 2 in homelab and 2 in devops-cli. No criterion failed `unrunnable_command`. Four proposals name a hook, and each hook is in the list: `check-yaml`, `check-json` and `kube-linter` with no stage option, and `kubeconform` with `--hook-stage manual` in devops-cli.
- The danielpetty.com item had 3 tries that failed for this check. Its preview round failed only for `unanswered_question`, which is a different cause.

## Existing Tool Considered
No open tool gives the hooks of a commit to a prompt. pre-commit has no command that lists the hooks of a config with their stages. The change adds no parser: it uses `precommit_hook_stages`, which reads the config with ruamel.yaml for the check. The cost is about 10 lines of code. No code is deleted.
