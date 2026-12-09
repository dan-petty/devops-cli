# Design

## Decisions

- One call after the phase rules: `if phase in {New, Judged, Researched, Ready} and resolve_answers_changed(item)` adds `Job.REFINE`. The rule does not depend on `refine.next_step` or on the body hash, because the selection of refine takes the item again on a changed answer in each case.
- `due.py` imports `resolve_answers_changed` from `refine_resolve`. One rule has one implementation, so the selection and `due_jobs` agree by construction. The import adds only that module.
- A person cause stays a skip condition, as the refined design of #8528 states. The selection of refine also takes an item at the step `person` again on a changed answer, so for this one case `due_jobs` stays narrower than the selection. A follow-up can change it.

## Rejected alternatives

- A `refine.at` key: it records the same fact a second time, and a time compare makes refine due again for an answers comment whose answers did not change.
- A copy of the two hash lines in `due.py`: two implementations drift.
