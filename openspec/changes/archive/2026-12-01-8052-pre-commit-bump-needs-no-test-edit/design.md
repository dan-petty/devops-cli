# Design

## Decisions

- Delete the whole test. After the two version assertions, it holds only assertions on values of `.pre-commit-config.yaml`.

## Rejected alternatives

- Remove only the two version assertions. The 15 other assertions of the test read values of the same file, which docs/TESTING.md allows in no test.
