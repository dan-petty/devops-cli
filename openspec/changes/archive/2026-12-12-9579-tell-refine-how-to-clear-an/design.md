# Design

## Decisions
- Put the remedy in the failure text, because the next request gives that text to the model as an entry of `judge_findings`, and the retry reads it at the place of the error.
- Put the rule where the criterion is written. `roadmap_refine_reply.md` describes `acceptance_criteria`, so the sentence about `*(target)*` and `*(example)*` goes there. The proposal prompt keeps its own sentence for the retry.
- Add no check. The `unknown_path` check and the marks exist (#8934).

## Rejected alternatives
- Mark a path that no tree holds as `*(target)*` in code: the model, not the code, knows whether the change creates a file. The check `missing_paths_in_text` in `src/devops_cli/docs/path_collector.py` would then pass a mistyped path, and the 8 of 43 stops include paths that exist elsewhere.
- Add a new failure class for a created file: the failure `unknown_path` already names the part and the path, so a class adds a code path with no new information.
