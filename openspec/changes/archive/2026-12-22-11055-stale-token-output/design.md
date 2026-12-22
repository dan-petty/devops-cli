# Design

## Decisions

### 1. The first line of the target deletes the outputs
The four patterns match each file that the target writes. The hand-written files are `src/devops_cli/design/css/**`, `fonts.css`, `fonts/`, `roles.ini`, the Python modules and `docs/assets/css/site/`, and no pattern matches them. The step of the workflow stays the same: `--ignore-removal` (#11036) makes a deleted file show in the diff.

### 2. A failed build has no guard
The `Makefile` has no check for a missing program in any target. `make` stops at the first command that fails, prints the error and gives exit code 2. The outputs are in git, so `git restore` gives them back.

### 3. The test holds the patterns to the sources
The test takes the outputs from the configs of `design/sd/` and the `cat` lines. It runs the delete line on a copy of the two folders. It fails when the line goes, when a pattern matches a hand-written file, and when a new output has a name that no pattern matches.

## Rejected alternatives
- **`style-dictionary clean`.** It deletes only the files that a config names.
- **A test that compares the committed files with the configs.** It needs a second list of the outputs outside the build. The step of the workflow already compares the tree with git.
- **Deletion of the full folders.** They hold hand-written files.
