# Design

## Decisions
- A command on a repository that the test names gets a recorded scenario: the pinned corpus of the retrieval eval, and a diff of two commits that the checkout does not hold.
- A command in a folder outside a repository gets a scripted answer (`outside_git`). A transcript cannot hold it: the text of git names the mount point of the host, and a review gives its folder a different name in each run.
- The origin and the commit of the working directory get a scripted answer, because the directory is the checkout and not a folder of the test.

## Rejected alternatives
- **Move the stage harness and the files that use it.** Rejected: these tests read a working tree, so a fake would hold a second git.
- **Remove the mark from the two tests that check the real git.** Rejected: `git config --global` must write the file that the environment names, and git must refuse a network remote.
