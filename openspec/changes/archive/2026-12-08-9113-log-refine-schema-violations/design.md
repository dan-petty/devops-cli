# Design

## Decisions
- Reuse the stage text. `first_violations` writes at most `CONST_ROADMAP_STAGE_VIOLATIONS_SHOWN` lines of the form `<loc> (<type>): <message>`. `ViolationText` masks secrets and cuts each field, so the warning holds no value of the reply.
- Put the helpers in `roadmap/failure.py`. Refine and stage both import that module, and refine does not import stage.

## Rejected alternatives
- Log the raw reply of the model: the reply can quote a secret or a private value, and #2562 forbids model text in the log.
- Record the violations on `RefineFailure` and in the job record: the log line is enough to find the cause, and the record format then needs a migration.
