# Design: #11103

`Coder` has no argument for the window, so the model must report it. `TaskWindowModel` overrides one property of `WrapperModel`.

## Rejected alternatives

- **Import the renamed private class.** Rejected: the next release can rename it again.
- **Add a `CompactionThreshold` beside the one of `Coder`.** Rejected: the threshold of `Coder` stays and clears at 140,000 tokens for a task with a larger window.
- **Set the window in the profile of each model.** Rejected: one model serves tasks with different windows.
