# Design: #11220

## Decisions
- **Revert #11042.** The one-container unit `_run_refine_job_item` is still in the code and did the work before 2026-12-22.
- **Test the commands of the manifest.** The old tests gave their own functions to the phases, or checked only the exit code of the command, so no test needed a model call or a write.

## Rejected alternatives
- Connect the five phases to the refine engine now: that is the work of #10265, with effort High, and the Service plans nothing until refine works.

## Risks
- One container holds the model key and the GitHub App key again, as before 2026-12-22. #10265 separates them.
