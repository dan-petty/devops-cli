# Spec Delta

## Purpose

Give review diff parsing the whole target path of each file block, also when the path contains a space, so file names and hunks carry the real path.

## ADDED Requirements

### Requirement: Diff file names with a space

`diff_file_names` and `extract_file_diff_hunks` SHALL take the file name of each file block from its `+++ b/` line, so a path with a space stays whole. A block with no `+++ b/` line SHALL fall back to the target path of its `diff --git a/<old> b/<target>` header, parsed without splitting at spaces. A `+++ /dev/null` line SHALL keep the target from the header.

#### Scenario: Path with a space in the header
- **WHEN** the test runs both functions on a block with `diff --git a/docs/my guide.md b/docs/my guide.md` and `+++ b/docs/my guide.md`
- **THEN** `diff_file_names` returns `docs/my guide.md` and `extract_file_diff_hunks` keys the hunks by `docs/my guide.md`.

#### Scenario: Header with no target line
- **WHEN** the test runs `diff_file_names` on a segment with only `diff --git a/old.py b/renamed.py`
- **THEN** the function returns `renamed.py`.

#### Scenario: Deleted file
- **WHEN** the test runs both functions on a block with `diff --git a/old.py b/old.py` and `+++ /dev/null`
- **THEN** the functions keep the target `old.py` from the header.
