# Design

## Decisions
- The 3 points share one rule, `falling_rule`, and one input, `SoftCapCase(rounds, current, previous)`. The digest holds counts only, so the decision line may hold it.
- A point asks no model (`asks_model=False`), so the rule always answers and a point needs no fitted cuts. Each point has a small cuts file with no cut, because the table of the settings and `DecisionPoint` need a path.
- The loader is a new module. The steps do not import the fit module for a value. The pin test reads `model_fields_set` of the section, so a default value is not a pin. `roadmap.refine.max_tries` is a new setting with the default `CONST_ROADMAP_REFINE_MAX_TRIES`.
- The id of an extension waits in the job record, comma separated: one run of work can extend more than one round, and the one end settles all ids. Fix-checks and fix-conflict write the id when they extend, with `confirm`. A plan writes nothing.
- Refine does not write in `_resolve_tries`, because the round may run with no writer. `_resolve_tries` keeps the pure rule (`rule_extends`) and gives the case in `JobFailure.extended`. `_failure_marks`, which only a write path calls, asks the point and records the id.
- A step that ends the work settles the ids: fix-checks at a green check (success) and at a stop (failure), fix-conflict at no conflict or a pushed rebase (success) and at a stop (failure), refine at a round with no job failure (success when the item is Ready, else failure) and at the step `failed` (failure).
- `record_outcome_of` writes the outcome from an id and a point name, because the run that ends the work holds no `DecisionRecord`.
- The bound goes from 92 to 128. A point with one resolver that supports rule mode has 12 label sets: 6 for `shadow` and `on`, 4 for `rule` and 2 fallbacks.
- `implement.repair_rounds` is also the number of repair rounds of the agent of an implement Job. That use keeps its setting; only the soft cap of fix-checks takes the loader.

## Rejected alternatives
- Ask the point inside `_resolve_tries`: a refine round with no writer would write a `decision` line with no id in the record.
- One id in the record: two extensions of one run would lose the id of the first.
- Lower the ceiling of `implement.repair_rounds` in the file to 5: the loader already clamps to the hard cap, and the fit owns the file.
