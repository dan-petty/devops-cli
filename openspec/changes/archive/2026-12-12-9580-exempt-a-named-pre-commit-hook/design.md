# Design

## Decisions
- Reuse `_is_exempt` with a needle. The `devops` path builds `devops <group>`, and the hook path uses the id of the hook. Both then share the test of the requirement text, the negation words and the target mark.
- Exempt only a hook that the config does not hold. A plan that adds a hook cannot have the hook in the config of the commit. A hook of the config has stages, and a command that names a wrong stage cannot run, whatever the requirement says.

## Rejected alternatives
- Exempt a named hook from the stage check too: `precommit_hook_stages` reads the stages of the config at the commit, so a hook in the config runs in the stages that the config gives, and a plan that changes its stages names the new stage in the command. A named hook with a wrong stage (`kube-linter` in the stage `manual`, `tests/roadmap/refine/test_roadmap_refine_proof_commands.py`) must still fail.
- Match the whole command `pre-commit run <hook>` in the requirement: the requirement of #7504 names a hook, and a hook is often named with no command, so the whole command would not exempt it. The text names a hook when its id is a whole word inside a code span: a hook id is often an ordinary word (`check`, `test`), so the id in plain words does not exempt it. The same rule holds for the negation words and the target mark: the scan reads only the ids that stand inside a code span of the criterion text, and the id in plain words after a negation word, or before a target mark, does not exempt the hook. The code spans come from the CommonMark parser (`markdown-it-py`), so plain words between two spans are not in a span.
