# Design

## Context

`resolve_premise_rule` (`src/devops_cli/roadmap/steps/premise.py`) judges an item with API reads only. Its rule `field_present` paired an absence phrase with each dotted name of the same line, and read the cited Python files for the member. `_decide` (`src/devops_cli/roadmap/stage/stage_job_phases.py`) runs `probe_premise` on each item, but ignored its false claims when the record held `premise.verdict` `pass`.

## Decisions

### Delete the rule and keep the probe

The probe takes the class immediately before the phrase and the field after it, and it reads the staging commit. On the 7 items that the old rule refused it finds no false claim. It costs at most `CONST_ROADMAP_STAGE_PROBE_MAX_COMMANDS` git commands, which the stage job runs in each case. So the condition on the recorded `pass` goes away, and the triage reads no file of the repository.

### Repair all completed dependencies at once

The rule collects each dependency that is closed as completed, and the repair removes all of them. A dependency that is closed as not planned refuses the item before that, because no repair helps: the item needs a decision.

### Record the reason

`premise.reason` holds the reason of a `reject`. A `pass` removes it. `FalsePremise.finder` names what found the false premise (`body`, `plan` or `triage`), and each value has its comment. A record of an earlier version holds no reason, so its comment names the rule.

## Rejected alternatives

- **Use the pairs of the probe in the triage step too.** Two readers of one claim stay, the triage needs the files of the repository through the API, and the measurement shows no item that the rule refused correctly.
- **Judge the item again at the start of the stage job.** The recorded verdict is the contract of the guard, and a second judgment there makes the verdict of a decision model useless later.

## Risks / Trade-offs

- **A false absence reaches refine in the mode `on`.** In this mode the old rule held the item before refine. Now the stage job returns it after refine, which costs one refine round. The 330 issues hold no such item. In the default mode `plan`, refine ran before the return in each case.
