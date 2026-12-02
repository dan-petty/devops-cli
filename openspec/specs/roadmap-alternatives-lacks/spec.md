# roadmap-alternatives-lacks Specification

## Purpose
Require a `fetch_page` read cited in `sources` before accepting `lacks` items on `covers` or `partly` alternatives replies.

## Requirements

### Requirement: The prompt requires a read before a lack claim
The alternatives check prompt MUST require a `fetch_page` read of the candidate's source or documentation before the reply writes a `lacks` item.

#### Scenario: The prompt holds the read-before-lack rule
- **WHEN** `tests/roadmap/test_roadmap_alternatives.py::test_the_prompt_requires_a_read_before_a_lack` loads `roadmap_alternatives.md` with `load_task_prompt`
- **THEN** the prompt states that a `lacks` item needs a `fetch_page` read and that a reply with no such read leaves `lacks` empty

### Requirement: A lack with no fetched page is dropped
The check MUST NOT write a `lacks` item for a `covers` or `partly` verdict when no URL of the reply's `sources` is a page that the run fetched.

#### Scenario: No fetched page is cited
- **WHEN** `tests/roadmap/test_roadmap_alternatives.py::test_a_lack_with_no_fetched_page_is_dropped` validates a `covers` or `partly` reply with a `lacks` item and no URL of its `sources` is in the fetched pages of the run
- **THEN** the check holds no `lacks` item, and the block says that the check did not verify the function

### Requirement: A lack with a fetched page is kept
The check SHALL keep a `lacks` item for a `covers` or `partly` verdict when a URL of the reply's `sources` is a page that the run fetched.

#### Scenario: A fetched page is cited
- **WHEN** `tests/roadmap/test_roadmap_alternatives.py::test_a_lack_with_a_fetched_page_is_kept` validates a `covers` or `partly` reply with a `lacks` item and one URL of its `sources` is in the fetched pages of the run
- **THEN** the check holds the `lacks` item, and the block lists it

### Requirement: The loky CPU-quota lack is dropped with no fetched page
The check SHALL drop a `lacks` item that says loky cannot read the CPU quota when the reply cites no fetched page of the loky source or documentation.

#### Scenario: The #8002 reply has no fetched page
- **WHEN** `tests/roadmap/test_roadmap_alternatives.py::test_the_loky_cpu_quota_lack_is_dropped_with_no_fetched_page` validates a reply with verdict `covers` for `loky`, a `lacks` item about the CPU quota, and no fetched page of the loky source
- **THEN** the check holds the verdict `covers` with the tool `loky`, and the block holds no `lacks` item
