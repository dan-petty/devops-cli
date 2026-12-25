# review-diff-paths Specification

## Purpose

Give the review the whole target path of each file block of a diff, also when the path has a space, so that each file name and each hunk has its real path.

## Requirements

### Requirement: Diff file names with a space

`diff_file_names` and `extract_file_diff_hunks` SHALL take the path of a file block from its `+++ b/` line before the first hunk. With no such line, or with `+++ /dev/null`, they SHALL take the whole target of the header `diff --git a/<old> b/<target>`. For a header in another form, they SHALL take its fourth word without the prefix `b/`, so the block keeps its own name and hunks.

#### Scenario: Path with a space in the header
- **WHEN** the test runs both functions on a block with `diff --git a/docs/my guide.md b/docs/my guide.md` and `+++ b/docs/my guide.md`
- **THEN** `diff_file_names` returns `docs/my guide.md` and `extract_file_diff_hunks` keys the hunks by `docs/my guide.md`.

#### Scenario: Header with no target line
- **WHEN** the test runs `diff_file_names` on a segment with only `diff --git a/old.py b/new name.py`
- **THEN** the function returns `new name.py`.

#### Scenario: Deleted file
- **WHEN** the test runs both functions on a block with `diff --git a/old.py b/old.py` and `+++ /dev/null`
- **THEN** the functions keep the target `old.py` from the header.

#### Scenario: Header in another form
- **WHEN** a diff has a block of `mod1.py` and then a block with a quoted path, a block with `diff.noprefix` (`diff --git one.py one.py`) or a block with `diff.mnemonicPrefix` (`diff --git i/one.py w/one.py`)
- **THEN** the second block has the fourth word of its header as its name and keeps its own hunks, and `mod1.py` keeps only its hunks.
