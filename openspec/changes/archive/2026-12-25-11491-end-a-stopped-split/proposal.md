# Let a stopped split go on with the missing parts

## Why

A run of `devops roadmap split` can stop between two writes: a rate limit of GitHub, a refused record lock (exit 75) or the end of the pod. The next run does not end such a split (#11491):

- The parent becomes a tracker when its first part is linked. `_is_excluded` refuses a tracker, so the resume that reads `split.parts` never runs while a part is open. The criteria of the missing parts then belong to no issue.
- The part goes on record last, after its create, its link and its Priority. No step looks for a part that exists, so a stop between the create and the record files the same part again.

Three causes give the same state with no stop from outside:

- `apply_intake` reports a failed link and does not raise. The split ignored the report, so it recorded a part that has no parent.
- The daily bound of 10 parts ended an item in the middle.
- Intake refuses a title summary over 60 characters, and the prompt allowed 72. The run raised at that part, after it filed the parts before it.

## What Changes

- The split records its plan as `split.plan` before the first create, and clears it after the comment on the parent. The mark means that a split has not ended.
- A run takes an item whose plan has at least one part, also when the parts make it a tracker. It uses the recorded plan and asks the model nothing.
- Each part holds a hidden marker with the parent, the index and the plan. The run finds a part that is not on record by the marker, links it when it has no parent, and records it.
- A failed create or link stops the run with an error, so no part without a parent goes on record.
- An item is filed only when all its missing parts fit in the bound of the day.
- A part that intake refuses fails the check of the plan, so the one repair call corrects it before the first create. The prompt gives the limit of 60 characters.

It fits one pull request.

## Capabilities

### Modified Capabilities

- `roadmap-split`: the trigger, the check of the plan, the resume and the bound of the day.

## Impact

- An item gets two more writes of its record: the plan and its end.
- An item that an older version left half split holds no plan, so this change does not repair it (`design.md`).
- #11403 changes `_check_part_bounds` and `_file_part` of the same module. The two changes do not depend on each other.

## Feasibility

- **The defect:** the parametrized test `test_a_run_after_a_stop_at_each_write_ends_the_split` stops a split before and after each of its 15 writes. On the base (seen at c82aac0e8) a stop at `add_sub_issue` files part 1 two times, and a stop at `set_field` or `set_marks` leaves 1 part of 3.
- **The adapter:** `test_the_next_run_on_github_ends_a_stopped_split` shows the same with `GitHubRoadmapStore` and the fake of the GitHub API.
- **The author of a part:** the pod of the split acts as the Service App, and `is_trusted` accepts the login of its bot from `service.github_app.slug`.

## Existing Tool Considered

The change builds no tool. It uses the form that the code base has: `task_publish.py` finds the issue of an action by a marker in its body, and the stage job keeps an intent mark (`stage.pending`) that its last write clears.
