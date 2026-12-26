# Design

## Decisions

- **The check asks for the label.** `_check_part_bounds` calls `requested_labels`, which `_file_part` calls for the label of the part. So a title passes when it gives a label, and a new type needs no second list.
- **The fault names the known types.** The prompt asks for a Conventional Commit title and does not list the types. The repair call holds the list of `CONST_ROADMAP_COMMIT_TYPE_LABELS`.

## Rejected alternatives

- **A refusal in `NewCandidate`.** Intake accepts a title with no type from a person: `refuse_long_summary` returns for it (`src/devops_cli/roadmap/intake/intake.py`). A person can file such an issue; a model that writes a plan can correct it.
- **A default label for such a part.** The title stays wrong, and the split does not know if the part is a defect, a feature or a task.
