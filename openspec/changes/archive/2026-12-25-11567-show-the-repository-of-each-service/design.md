# Design: #11567

## Decisions
- The repository comes from the labels of the manifest of the Application. The command loads each manifest already, so the change makes no more requests.
- The check of the labels runs for each `--format`. It comes before the comparison of the file, because the comparison says only that the file is out of date.
- A run with no `--check` shows an empty repository for an Application with no labels, so a person can write the file first and correct the labels then.
- An Application that no service names is not in the catalog, so the check does not read its labels.

## Rejected alternatives
- An optional field `repo` in `catalog.toml`. It is a second copy of the labels, with a value for each service.
- A warning for an absent label. It lets an incomplete column pass.
