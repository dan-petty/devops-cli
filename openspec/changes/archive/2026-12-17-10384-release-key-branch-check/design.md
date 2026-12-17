# Design

## Decisions

- **One check for each environment that gets the key.** `_secret_value` in `settings_rows.py` gives a value only for `RELEASE_APP_PRIVATE_KEY`, so row 6 seals no other secret. The row checks each environment that lists this name, under any environment name, before its first write.
- **Row 6 reads the live environment.** The result of row 5 does not count. The read thus covers `--only 6`, a write of row 5 that fails, a rotation and a branch policy that row 5 keeps: `_branch_policy_changes` adds policies and removes none.
- **A plan with row 5 keeps row 6 `pending` for an absent environment of the baseline.** A plan writes nothing, and row 5 of a confirm creates the environment. The plan of a new repository must still name a missing key (scenario "A missing release key"). A confirm has no such exception.

## Rejected alternatives

- **Skip row 6 when row 5 fails.** It does not cover `--only 6`, where row 5 does not run, and `_branch_policy_changes` in `settings_rows.py` leaves an extra policy in place when row 5 passes.
- **Row 5 removes each extra branch policy.** The rows of row 5 in `ROUTES` of `routes.py` are one `PUT`, two `POST` and one `PATCH`, with no `DELETE`. A removal would delete a policy that a person set, and it would not cover `--only 6`.
