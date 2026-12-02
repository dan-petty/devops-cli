# Design

## Decisions

- **Delete a test when each of its asserts compares source content with a literal.**: A change of the content that changes no logic fails such a test, so it costs an edit and guards nothing.
- **Keep a relation.**: A bound between two limits, a table that names only members of an enum, a name that resolves to a real object, and a set that two sources must share all fail when logic breaks.
- **Delete the literal assert of a mixed test and keep the rest.**: The relation assert still guards logic.
- **Keep the gray cases.**: A published contract that a consumer reads, such as a metric name, a stored status name or an allow list of a security boundary, needs a decision of the owner.

## Rejected alternatives

- **A committed detector of such tests.**: The scan is a heuristic with false positives, and a test of tests adds code to keep.
- **Change each literal into a variable of the test.**: The test would still repeat the source.
