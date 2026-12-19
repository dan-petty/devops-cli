# test-git-live-mark Specification

## Purpose

Purpose of the test-git-live-mark capability: a test starts real git only when it carries the live mark for git.

## Requirements

### Requirement: A real git start needs the live mark
The process guard of the test suite SHALL refuse a start of `git` in a test that has no `@pytest.mark.live("git")` mark. The guard SHALL read the marks before the fixtures of the test set up.

#### Scenario: A test with no mark starts git
- **WHEN** a test with no live mark starts `git`
- **THEN** the test fails, also when the code under test catches the error

#### Scenario: A marked test uses a session-scoped fixture that starts git
- **WHEN** a test with `@pytest.mark.live("git")` requests a session-scoped fixture that starts `git`
- **THEN** the start passes
