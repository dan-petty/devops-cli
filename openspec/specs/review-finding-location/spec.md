# review-finding-location Specification

## Purpose

How the location of a review finding is canonicalized: a location that a scanner gives is kept exact, and a location that a model writes in prose is extracted from it.

## Requirements

### Requirement: A scanner location keeps every space
`canonicalize_finding_location` SHALL keep each space inside a path. It SHALL still normalize a markdown link, a `#L` anchor and a `, lines` suffix as it does for a path with no space.

#### Scenario: A path with a space and a line
- **WHEN** `canonicalize_finding_location('sub dir/b.py:21')` runs
- **THEN** it returns `sub dir/b.py:21`

#### Scenario: A path with a space and an anchor
- **WHEN** `canonicalize_finding_location('sub dir/b.py#L7')` runs
- **THEN** it returns `sub dir/b.py:7`

#### Scenario: A path with a space and a lines suffix
- **WHEN** `canonicalize_finding_location('sub dir/b.py, lines 12-20')` runs
- **THEN** it returns `sub dir/b.py:12-20`

### Requirement: The display finding keeps a scanner location whole
The `Finding` location validator SHALL keep the whole location that a scanner gives it.

#### Scenario: A finding at a path with a space
- **WHEN** a test builds `Finding(severity='HIGH', location='sub dir/b.py:21', title='t')`
- **THEN** `finding.location` is `sub dir/b.py:21`

#### Scenario: A finding at a path with a space is not empty
- **WHEN** a test builds `Finding(severity='HIGH', location='sub dir/b.py:21', title='t')`
- **THEN** `finding.is_empty` is `False`

### Requirement: A model location is extracted from prose
`canonicalize_model_finding_location` SHALL extract the location embedded in text that a model writes.

#### Scenario: Prose with an embedded location
- **WHEN** `canonicalize_model_finding_location('the defect is in src/a.py:12')` runs
- **THEN** it returns `src/a.py:12`

#### Scenario: Text with no embedded location
- **WHEN** `canonicalize_model_finding_location('We need to examine the query parser closely')` runs
- **THEN** it returns the empty string

### Requirement: The model parser extracts the location before it builds a finding
`parse_review_response` SHALL apply `canonicalize_model_finding_location` to the location of each raw finding of a reply before it validates the `Finding`.

#### Scenario: A model reply with a prose location
- **WHEN** the test parses a reply whose finding holds the location `the defect is in src/a.py:12`
- **THEN** the parsed finding's location is `src/a.py:12`

### Requirement: Admission accepts a scanner location with a space
Review admission SHALL accept a scanner finding whose location names a file of the commit and a path that holds a space. It SHALL record no `path-not-in-commit` rejection for it.

#### Scenario: A finding at a path with a space
- **WHEN** the test admits a finding at `sub dir/b.py:21` against a commit that holds `sub dir/b.py`
- **THEN** admission reports no `path-not-in-commit` error and returns one finding whose path is `sub dir/b.py` and line is 21
