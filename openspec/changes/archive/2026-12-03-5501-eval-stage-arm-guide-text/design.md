# Design

## Decisions

- The guide client sits in the eval run, between the recorder and the planner client. The live planner and the render of the change folder stay as they are.
- The guide text goes after the instructions of the plan call and not after the request text. The request text is a JSON object that the cache break splits, so the break stays valid.
- The guide text lives in `docs/roadmap/stage-guide.md` and the run reads it at run time. A docs file keeps the text reviewable and out of the code.
- The pass measure reuses the gates of the replay and the file rules of the plan check. No second scorer exists that can drift from them.
- The exact p comes from `scipy.stats.binomtest` on the discordant pairs. The lift is the difference of the pass counts over the pairs.
- Each result row carries its arm. The analysis joins rows by case across the stored reports, and an old row with no arm reads as arm A.
- The analysis is the form `arms` of the same command. The compare form varies the toolset in one invocation and holds no repeats, so it is the wrong place.

## Rejected alternatives

- A parameter on the planner of the job: it changes the live planner signature for an eval-only switch.
- Guide text in the render of the change folder: that code writes the files, so a comment there never reaches the planner.
- `statsmodels.stats.contingency_tables.mcnemar`: it gives the same exact p and adds a second path to the same value.
- A hand-written exact test: it duplicates `binomtest` and adds code to keep.
- The arm in the name of the report file or of the case: an old file carries no arm, and other code matches a case by its name.
