# task-comment-row Specification

## Purpose

Count the refused repeat comments of the task job apart from those of the refine job.

## Requirements

### Requirement: Task comments have their own row
The comment registry SHALL give the `task` comment job the row `task`, so that a refused task comment does not count as a refine comment.

#### Scenario: A refused task repeat
- **WHEN** a task comment repeats on one issue
- **THEN** the counter adds one under the row `task` and nothing under the row `refine`
