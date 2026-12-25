# Design

## Decisions

- **5 minutes.** The comment above `jobs` in `ci.yml` gives the rule: about two times the longest run of the job, and 5 minutes at least. Two times the longest run that passed (107 s) is below 4 minutes, so the minimum applies. A checkout of 110 s and the usual 80 s of the other steps fit.

## Rejected alternatives

- **3 or 4 minutes.** The cancelled run needed about 190 s: 110 s of checkout and about 80 s of tests. 4 minutes is sufficient for it, but it is below the minimum of the rule in `ci.yml`.
- **A second try of the checkout step.** `actions/checkout` tries a failed fetch again, but this fetch was slow and did not fail.
- **Only a new try of a cancelled check by the Service.** #11599 asks for this. It repairs the result, and each such try costs a full run of all checks.
