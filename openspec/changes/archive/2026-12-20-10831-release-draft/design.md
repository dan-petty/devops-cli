# Design

## Decisions
The draft covers only the upload of the package files. Image jobs report their own result and are re-run on failure.

## Rejected alternatives
- Delete old drafts in the guard: more code for a state that this change does not create.
- Retry each failing image step: it does not stop a draft after the last failure.
