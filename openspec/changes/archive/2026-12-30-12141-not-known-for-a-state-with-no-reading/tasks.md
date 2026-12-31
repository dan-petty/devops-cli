# Tasks

## 1. The state "Not known"

- [x] 1.1 Write the tests for a review with no reading, and see them fail
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_absent_readings.py`
- [x] 1.2 Give the state to the tiles, the tables and the summaries of the review
  - Verification: `$ uv run pytest tests/roadmap/project_review`
- [x] 1.3 Add the role `UNKNOWN` to the terminal states
  - Verification: `$ uv run pytest tests/output/test_theme_roles.py`

## 2. The chart series

- [x] 2.1 Write the tests for the colors, the series "Other" and the color of an entity, and see them fail
  - Verification: `$ uv run pytest tests/roadmap/project_review/test_review_page.py`
- [x] 2.2 Set the colors in the chart specs and in the renderer, and build the bundle
  - Verification: `$ make web-ui`

## 3. The look

- [x] 3.1 Draw one review with readings and one without, in the light and the dark theme, and look at the pictures
  - Verification: manual. Compare the pictures of the two pages before and after the change.

## Workflow follow-up

- Pending a person: review the diff in tuicr (`tuicr -r origin/main..HEAD`).
