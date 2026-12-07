# Design

## Decisions

### The actor of the last title change decides a person's edit

The store reads the title changes of the timeline with `_RENAMES_QUERY` (`src/devops_cli/roadmap/stores/github_store.py:700-707`). The query adds `actor { __typename }` to the `RenamedTitleEvent` selection, so the read sends the same request. `last_title_rename(number)` returns the newest change as `TitleRename(at, by_person)`, where `by_person` is true when the actor's `__typename` is `User`.

The retitle step keeps the title when `by_person` is true. A rename by the App `devops-cli-service` has the actor type `Bot`, so it is not a person's edit, and the retitle rules and the intake rewrite apply to it.

### The intake rewrite of a placed item needs a current mark

Intake reads `retitle.fault` for a placed item only when `retitle.checked` equals `skip_hash(item)`. `skip_hash` hashes the title, the body and the `stage.pr` mark, which are the inputs that the retitle step read when it wrote the fault. A mark for an older title fails this check, and the next retitle pass checks the item again and writes a new mark.

Candidates keep the current read. The candidate path passes the fault to the triage prompt only, and its tests seed marks without `retitle.checked`.

## Rejected alternatives

- Exclude more job comments from the time rule. Rejected: each new job comment reopens the gap. The refine comment `<!-- devops roadmap refine: next step -->` is one example (`src/devops_cli/roadmap/stores/comment_registry.py:153`), and the rule has no end.
- Record the person's edit in the job record when the step sees it. Rejected: the step runs on a schedule, so a rename that happens between two runs leaves no record of who made it. The timeline keeps the actor, so the read needs no write.
- Compare the title with the title that the last job wrote. Rejected: intake writes titles through the same store, and a stored title needs a write on every rename. The timeline already holds the actor, so no write is needed.
- Check the mark in the retitle step only. Rejected: the bug is in intake, which rewrites the title in its own run after a scoped intake of an `edited` webhook (`src/devops_cli/roadmap/run.py:1549`).
