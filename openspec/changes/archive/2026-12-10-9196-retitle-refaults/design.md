# Design

## Decisions

- The digest and the section check read one text, `text_of_a_person(item.body)`, so a heading that only the refine section holds does not count and a refine round cannot change the result.
- The forms cache is module-level and keyed by repository name, with a lock and the timer `clock.monotonic`. A failed read raises and leaves nothing held. Forms from `template_dir` or `required_sections_by_form` are not held: callers give them.
- `reset_forms_reads` clears the cache, and the test conftest calls it, as for the traffic reads.

## Rejected alternatives

- Whole body in the digest: a refine round changes it.
- Early return only: a run with one due item would still read each form.
