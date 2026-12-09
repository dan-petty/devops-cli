# Design

## Decisions

- The check is a pure function of text, `unrunnable_commands(text, hook_stages, exempt_text)`, in its own module, so `refine.py` only calls it. `form_checks` and `form_check_details` take `hook_stages`; the devops check needs no repository data and always runs, and the hook check runs only when the round read a config.
- A plain-text command needs the explicit form `uv run devops`. A word `devops` in prose then gives no command.
- A criterion that adds a command, or tests that a deleted command is refused, names the command in its requirement. That is the exemption rule, with negation words and the marks `(target)` and `(example)` of the path check. This keeps items that add a command from failing the form check for ever.
- A hook of a remote repository with no `stages` in the config takes any stage: the manifest of the hook is not read.
- An old section is due when its recorded rules version is older than `CONST_ROADMAP_REFINE_RULES_SINCE` and it names a `devops` command that does not resolve. A round records the version also when its job fails, so the item gets one round.

## Rejected alternatives

- A model or Jev check of each criterion: not deterministic, and one model call for each item.
- Only a body edit of the open items: the next round reads the old section and can write the command again (#4693, #4699).
- Only a later `CONST_ROADMAP_REFINE_RULES_SINCE`: it gives no round to an item at the step Ready.
- Check the scenario lines of `openspec/specs` in this change: the resolver gives 117 findings in 44 specs, so a mark must come first (#9189).
