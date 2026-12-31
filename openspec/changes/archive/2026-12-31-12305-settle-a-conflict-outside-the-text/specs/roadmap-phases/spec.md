# Spec Delta

## MODIFIED Requirements

### Requirement: One shared model conflict step settles remaining stops
The shared rebase helper SHALL run generated-document and lockfile rules first. For each other unmerged path it SHALL give the model conflict resolver the text that `git merge-file` writes from the index stages, with a number at each conflict block, the sides that hold the file and the change `plan_scope`, without GitHub credentials in the environment. The resolver SHALL give back one side or a text for each block, and the helper SHALL keep each byte outside the blocks as git merged it.

#### Scenario: Model receives conflict inputs and resolves rebase
- **WHEN** a test creates a source-file conflict in a temporary repository and runs the agent phase with a fake model
- **THEN** the model receives the conflicted path, a block with the `ours`, `base` and `theirs` texts, and the change `plan_scope`, the environment holds no GitHub token, and `rebase --continue` finishes

#### Scenario: A short conflict in a long file
- **WHEN** the two sides change the same line of a file of 5,000 lines, and the fake model gives back that one line
- **THEN** the request holds the file one time, and each other line of the file stays as git merged it

#### Scenario: A reply that does not fit the blocks
- **WHEN** the reply misses a block, names an unknown block, gives a block two times, gives a side together with a text or keeps a conflict marker
- **THEN** the model gets the reason one time, and a second such reply leaves the stop unsettled

#### Scenario: A file that one side deleted
- **WHEN** one side deleted the file and the model takes that side
- **THEN** the helper deletes the file, and the other side keeps the file with the text of that side

#### Scenario: A conflict that is not in the text
- **WHEN** git reports a conflict of a file whose text merges with no conflict, such as a file that one side renamed and the other side deleted
- **THEN** the request holds the full file as one block, and the file ends with the side that the model takes

#### Scenario: A conflict whose index stages do not hold the two sides
- **WHEN** the two sides rename one file to different names, a renamed file meets a new file of the same name, or a file meets a folder of the same name
- **THEN** the stop stays unsettled with the message of git, and the model gets no request

#### Scenario: Line ends and bytes outside the blocks
- **WHEN** a file has CRLF line ends, bytes that are no UTF-8 text or no newline at its end
- **THEN** those bytes stay, and the text of the reply gets the line ends of the file

#### Scenario: Generated files use rules before the model
- **WHEN** a rebase stops on a generated document and `uv.lock`
- **THEN** the step settles those files with `--ours` and `uv lock` without invoking the conflict model
