# Design

## Decisions

- **4 minutes.** This is more than 2 times the longest run that passed (107 s), so a checkout of 110 s and the usual 80 s of the other steps fit. It is the largest whole number below the 5 minutes of `AGENTS.md`.

## Rejected alternatives

- **3 minutes.** The cancelled run needed about 190 s: 110 s of checkout and about 80 s of tests.
- **A second try of the checkout step.** `actions/checkout` tries a failed fetch again, but this fetch was slow and did not fail.
- **Only a new try of a cancelled check by the Service.** #11599 asks for this. It repairs the result, and each such try costs a full run of all checks.
