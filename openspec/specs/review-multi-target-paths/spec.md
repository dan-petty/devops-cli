# review-multi-target-paths Specification

## Purpose

How a path review of more than one target names the file of each page, resolves that name to a file of the target it came from, and keeps the routing of each target's planning documents and generated references.

## Requirements

### Requirement: A page of a multi-target path review names its own target's file

A path review of more than one target that is not in one repository SHALL label each page's file relative to the deepest directory that holds every target. This includes the pages of a watch review of more than one target. It SHALL label each file that it routes to the secret scan from the same directory. Two targets that hold a file of the same name SHALL give that file two labels, one for each target.

#### Scenario: Two targets hold a file of the same name

- **WHEN** `tests/ai/review/test_review_path_routing.py` prepares a path review of the two folders `one` and `two` under one folder, with `pattern` `*.py`, each folder holding `same.py` with different text
- **THEN** the pages name `one/same.py` and `two/same.py`, and one page holds the text of each file

#### Scenario: Only the second target holds a file

- **WHEN** the same review runs with `only.py` in `two` alone
- **THEN** the page for `only.py` names `two/only.py`

#### Scenario: A watch review labels a changed file of the second target

- **WHEN** `tests/ai/review/test_review_path_routing.py` prepares a watch review of the changed file `two/same.py`, with targets `one` and `two` that are repositories holding different `same.py` files
- **THEN** the page names `two/same.py` and holds the text of `two/same.py`

#### Scenario: A watch review labels a changed file of the first target

- **WHEN** the same watch review prepares the changed file `one/same.py`
- **THEN** the page names `one/same.py` and holds the text of `one/same.py`

### Requirement: Targets of one repository, and one target, keep their labels

A path review of more than one target that is in one repository SHALL keep the label it gives today, relative to that repository and else to the target folder. A path review of one target SHALL keep the label it gives today, relative to the repository of the target and else to the target folder.

#### Scenario: One target keeps its label

- **WHEN** `tests/ai/review/test_review_path_routing.py` prepares a path review of one folder `one` that holds `same.py`
- **THEN** the page names `same.py`

#### Scenario: Two folders of one repository keep their repository labels

- **WHEN** `tests/ai/review/test_review_path_routing.py` prepares a path review of the folders `pkg/one` and `pkg/two` of one repository, each holding `same.py`
- **THEN** the pages name `pkg/one/same.py` and `pkg/two/same.py`, and no label root is set

#### Scenario: A watch review of one target keeps its label

- **WHEN** `tests/ai/review/test_review_path_routing.py` prepares a watch review of the changed file `same.py` with only the target `one`
- **THEN** the page names `same.py`, no label root is set, and the label resolves to `one/same.py`

#### Scenario: A watch review of two folders of one repository keeps its repository labels

- **WHEN** `tests/ai/review/test_review_path_routing.py` prepares a watch review of changed files in `pkg/one` and `pkg/two` of one repository, each folder holding `same.py`
- **THEN** the pages name `pkg/one/same.py` and `pkg/two/same.py`, no label root is set, and each label resolves to its own file

### Requirement: A routed file of a later target stays off the pages

A path review of more than one target SHALL decide whether a file is a planning document, a generated reference or a lockfile with the label that the file has inside its repository and target folder, and SHALL then give that file its multi-target label for the secret scan. Such a file SHALL NOT appear on a page, and its label SHALL resolve to the file.

#### Scenario: The second target holds a planning document

- **WHEN** `tests/ai/review/test_review_path_routing.py` prepares a path review of `one` and `two`, and `two` holds `openspec/changes/1-x/tasks.md`
- **THEN** no page names that file, the secret-scan files name `two/openspec/changes/1-x/tasks.md`, and that label resolves to the file

### Requirement: Each page of a multi-target path review resolves to its own target's file

The review pipeline SHALL resolve the file of each page of a multi-target path review against the directory that the label is relative to, and SHALL NOT resolve it inside the folder of another target. The resolved file SHALL stay inside one of the targets, so a label SHALL NOT resolve to a file outside every target even when that file exists below the label root. A label SHALL resolve to a file that exists when the page builder collected that file.

#### Scenario: A file that only the second target holds resolves

- **WHEN** the review of `one` and `two` resolves the label of the page of `only.py`, which only `two` holds
- **THEN** the resolved path is `two/only.py` and the path exists

#### Scenario: The text of a page is the text of the file it resolves to

- **WHEN** the review of `one` and `two` resolves the label of the page of `two/same.py`
- **THEN** the resolved path is `two/same.py`, and the text that the page holds is the text of `two/same.py`, not the text of `one/same.py`

#### Scenario: A symlink to a file of another target

- **WHEN** the review of `one` and `two` resolves the label of the page of `two/link.py`, a symlink to `one/real.py`
- **THEN** the page holds the text of `one/real.py`, and the resolved path is `one/real.py`

#### Scenario: A label outside the targets has no file

- **WHEN** the review of `one` and `two` resolves the label `outside.py`, and the label root also holds a file at the fallback path
- **THEN** the resolved path does not exist

#### Scenario: A watch review resolves each changed file to its own target

- **WHEN** `devops review path --watch` reviews the changed file `two/same.py` with targets `one` and `two`, each a repository holding `same.py` with different text, and the prepared pages go to the multi-target review plan
- **THEN** the plan sets the label root to the folder that holds both targets and the label targets to both, the page names `two/same.py`, and the pipeline resolves that label to `two/same.py`, whose text the page holds

#### Scenario: A watch review resolves a changed file of the first target

- **WHEN** the same watch review reviews the changed file `one/same.py`
- **THEN** the page names `one/same.py`, and the pipeline resolves that label to `one/same.py`, whose text the page holds

#### Scenario: One target resolves as before

- **WHEN** a path review of the one folder `one` resolves the label `same.py`
- **THEN** the resolved path is `one/same.py`

#### Scenario: Two folders of one repository resolve as before

- **WHEN** the review of the folders `pkg/one` and `pkg/two` of one repository resolves the labels `pkg/one/same.py` and `pkg/two/same.py`
- **THEN** each resolved path is the file of its own folder, and both exist
