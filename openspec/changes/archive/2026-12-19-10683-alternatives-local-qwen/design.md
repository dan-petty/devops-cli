# Design

## Decisions
- Change only the model and the window of the task. The window is 262,144 tokens, the window of the qwen tiers. The structured-output retries stay as they are.
- Write the revert rule in the comment of the task: revert if the 7-day grade falls below 90%, if the largest request passes 256,000 tokens, or if more than 5% of the runs end with no structured reply.
- Change the sandbox file with the base file, because a test requires the sandbox config to equal the base config without credentials (#4147).

## Rejected alternatives
- Move `review` too. Its result line holds no request size and no measure of verdict quality, so it cannot qualify (#10689).
- Add context compaction first. The requests of `alternatives` use 12% of the window, so the window was not the cause of the first failure. Compaction is #10678.
