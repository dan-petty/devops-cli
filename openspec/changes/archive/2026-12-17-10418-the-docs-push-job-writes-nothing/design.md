# Design

## Decisions

- Keep the push Job and its launch. It reports the findings in its log.
- Remove `--confirm` from its args, so no row mode lets it write.

## Rejected alternatives

- A model key in the container `publish`. That container holds the GitHub App key, and the admission policy keeps the model key away from it.
- A filer in `publish` that calls no model. Intake finds duplicates and sets the priority with the model.
- No push Job. That removes a trigger that a later design can use.
