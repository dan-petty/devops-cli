# Design

## Decisions

- **Invented text in the form of a real item.** Each new text has the headings of an agent-filed item, with commands, counts and log lines. It holds the sentence that leads to the wrong priority, and the facts that give the correct one.
- **The repository name shows an invented case.** The report prints `PriorityCase.name` (`src/devops_cli/roadmap/priority_eval.py:96`), which starts with the repository. The duplicate evaluation already has an invented repository, `example/roadmap` (`src/devops_cli/roadmap/duplicate_eval.py:50`).
- **Each new body has fewer than 4,000 characters.** Intake sends the first 4,000 characters of a body to the model (`src/devops_cli/roadmap/intake/intake.py:1581`), so the model sees the whole text.
- **No new text names the priority that it should get.** The model must find the rule in its prompt.
- **Intake refuses the evidence of `example/platform#104`.** The cited run is only the last part of a Job name, and `Subject.cites` (`src/devops_cli/roadmap/intake/intake.py:382`) needs a whole word. The checked fact alone gives `P0-Critical`. So the case shows that refused evidence does not lower a checked fact.

## Rejected alternatives

- **Remove the 4 cases.** The 13 cases of devops-cli hold no corrected priority `P1-High` and no fact `error_rate_degradation`. The bar of 13 matches (`src/devops_cli/roadmap/priority_eval.py:42`) would also need a match in each case.
- **Take 4 other issues of devops-cli.** #9557 names no devops-cli item for a feature that never worked, and none for the severity of an incident. A case from a newer issue needs a new agent check of its priority.
- **A field that marks an invented case.** `PriorityCase` refuses an unknown field (`extra="forbid"`), and the report prints no field except the name and the priorities. The field needs code in both places, and the repository name already shows the fact.
- **Shorten the 4 texts.** A reader cannot compare a shorter text with its source either.
