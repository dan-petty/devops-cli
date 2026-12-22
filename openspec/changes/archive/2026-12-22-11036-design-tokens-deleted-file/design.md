# Design

## Decisions

### 1. The step keeps `git add` and `git diff`
One option of `git add` corrects the step. The two git commands stay, and the step of the UI bundle has the same form.

### 2. The test runs the script of the workflow
The test reads the `run` text of the step and runs it with `sh -e`. It covers an equal build, and a changed, a new and a removed output, in each of the two folders. A change of the script in the workflow thus gets the same test.

## Rejected alternatives
- **`git status --porcelain`.** It shows each difference, but its exit code is 0. The step would need a shell test for the output text.
- **A test that compares the text of the step.** It does not show that the script finds a removed file.

## Limits
`make design-tokens` deletes no file. The job thus does not find a committed output that no config and no `cat` line of the target writes. #11055 is the item for it.
