# roadmap-project-review/run Specification

## Purpose
Resolve the review window, write the git facts and the report data, and refuse an invalid window or repository.

## Requirements

### Requirement: A review window is half-open on first-parent commits and UTC times
`devops roadmap review run` SHALL take one window: `--version A..B`, `--since` with `--until`, `--week` or `--last`. A tag SHALL become its commit and commit time. A time SHALL become an aware UTC value, UTC when it has no offset, and the last first-parent commit of the default branch at or before it. The base commit and the start time SHALL be out of the window, and the head commit and the end time SHALL be in.

#### Scenario: Tags in two time zones compare by the instant
- **WHEN** `v1.1.0` is created at +02:00 and `v1.1.1` at -07:00, and the review resolves the week `2026-W40`
- **THEN** the tags of the week are `v1.1.0` only, by the UTC instant of each tag

#### Scenario: The base tag is out of a version window
- **WHEN** the review resolves `--version v1.0.0..v1.1.1`
- **THEN** the window starts at the commit time of `v1.0.0`, which is out, and its release tags are `v1.1.0` and `v1.1.1`

#### Scenario: A period takes the last first-parent commit at or before each time
- **WHEN** the review resolves `--since 2026-10-03T10:00:00Z --until 2026-10-05T06:30:00Z`
- **THEN** the base and head commits are the commits of `v1.1.0` and `v1.1.1`, and the previous window is `20261001T1330Z..20261003T1000Z`

#### Scenario: Two windows are refused before any read
- **WHEN** a person gives `--version v1.0.0..v1.1.1` and `--last 7d`
- **THEN** the command exits 1 with a message that asks for one window, and it starts no program
### Requirement: The review writes each git fact of the window with its source
The review SHALL write `data.json` and its JSON Schema `data.schema.json`. Each fact SHALL hold an id, a section, a value, a unit, `n`, a source, the exact query, a definition, `read_at` and a status of `ok`, `expired`, `skipped` or `error`; a fact that is not `ok` SHALL give a reason.

#### Scenario: A run writes data.json under the data directory
- **WHEN** a person runs `devops roadmap review run --version v1.0.0..v1.1.1 --json` in a checkout of `example/project`
- **THEN** the command writes `project-review/example/project/v1.0.0..v1.1.1/data.json` and `data.schema.json` under the data directory, and prints the same data

#### Scenario: A review with no lizard skips the complexity and says why
- **WHEN** lizard is not installed
- **THEN** the fact `lizard.complexity` has no value, the status `skipped`, and a reason that names the extra `review`

#### Scenario: A fact that is not ok must say why
- **WHEN** a fact has the status `error` and no reason
- **THEN** the model refuses the fact
### Requirement: The review writes the facts in a fixed order with the disagreements and the read counts
The facts in `data.json` SHALL be the commits, their types, the net change and the churn with generated paths apart, the release tags, the hot files and the complexity, the `functional.change` fact when the catalog result holds no `ok` fact whose id starts with `openspec.`, then each fact of the catalog in the catalog order. `data.json` SHALL also hold the disagreements, and the count of the reads of each reader kind with the seconds of the collection.

#### Scenario: The facts of a fixture catalog follow the git facts
- **WHEN** the review runs with a fixture catalog of two facts in the section `service` and no `ok` OpenSpec fact
- **THEN** `data.json` holds the git facts with section `changes`, then `functional.change` with section `changes`, then the two facts with section `service`, and the count of the reads of each reader kind
### Requirement: Hot files follow renames
The hot-file fact SHALL count a commit at an old path of a renamed file for the row of the path at the head, SHALL name each old path in the row, and SHALL leave out the paths that `.gitattributes` of the head marks `linguist-generated`.

#### Scenario: A commit at an old name counts for the path at the head
- **WHEN** `a.py` becomes `b.py` and then `c.py` in the window, and four commits touch the file
- **THEN** the row of `c.py` counts 4 commits and names `b.py` and `a.py`
### Requirement: A dry run of the review starts no program
With a window option, `devops roadmap review run --dry-run` SHALL print the ordered git commands, shared reads, and catalog facts with read placeholders. With no window option, it SHALL list each `service.repos` repository with section titles, fact IDs, unset settings, and condition text. It SHALL start no program, send no request, open no connection, and write no file.

#### Scenario: A dry run lists the git commands
- **WHEN** a person runs `devops roadmap review run --version v1.0.0..v1.1.1 --dry-run`
- **THEN** the output lists the `git log` command of each tag and the first-parent log of `<base commit>..<head commit>`, and no program starts

#### Scenario: A dry run lists the catalog queries and sends no request
- **WHEN** a person runs `devops roadmap review run --last 7d --dry-run` with fakes of GitHub, Prometheus, Loki and the processes that record each call
- **THEN** the output lists each fact id of the catalog with its rendered query, and each fake records 0 calls

#### Scenario: A dry run with no window lists each repository of service.repos
- **WHEN** a person runs `devops roadmap review run --dry-run` with no window option while `service.repos` names 7 repositories and `prometheus.url` is unset, with fakes of GitHub, Prometheus, Loki and the processes recording each call
- **THEN** the output holds one block for each of the 7 repositories containing every catalog section title and fact id, `The setting prometheus.url has no value.` on `prometheus.*` facts, `the base and the head commits hold openspec/specs` on `openspec.*` facts, and zero calls on any fake
### Requirement: The review refuses a repository that is not the origin of the checkout
When `--repo` names a repository that is not the origin of the checkout, the command SHALL exit 1 with a message that names both, and SHALL write no file.

#### Scenario: Another repository is refused
- **WHEN** a person runs the review with `--repo example/other` in a checkout of `example/project`
- **THEN** the command exits 1, the message names `example/project`, and no folder is written
### Requirement: A version window needs a tag that matches the tag pattern
The project review SHALL read the review tag pattern from `[review] tag_pattern` of `.devops/roadmap.toml` in the checkout, SHALL use `v*` when the file or key is absent, SHALL reject invalid patterns (`ConfigurationError`), and SHALL refuse a version window when no tag of the repository matches the pattern with an error that names `tag_pattern` and the pattern before any commit lookup.

#### Scenario: A repository with no tag that matches the tag pattern
- **WHEN** a fixture checkout holds tags that do not match the configured `[review] tag_pattern` (for example empty tags for `release-*`)
- **THEN** `resolve_window` raises `RoadmapReviewError` whose message names `tag_pattern` and the pattern, and starts no git command

#### Scenario: A checkout with no review table
- **WHEN** a fixture checkout has no `[review]` table in `.devops/roadmap.toml` and holds `v1.0.0..v1.1.1` tags
- **THEN** the default pattern `v*` matches those tags and accepts the version window
### Requirement: The functional change comes from the CHANGELOG without openspec
The project review SHALL record `functional.change` from bullet items under the `### Features` and `### Bug Fixes` headings of the first release (`## ...`) of `CHANGELOG.md` when the catalog result holds no `ok` fact whose id starts with `openspec.`, and the fact MUST name `changelog` as its `source`.

#### Scenario: A repository without openspec
- **WHEN** a fixture checkout holds a `CHANGELOG.md` with Features or Bug Fixes items and the catalog result holds no `ok` OpenSpec fact
- **THEN** `functional.change` holds those items and names `changelog` as its `source`
### Requirement: The functional change falls back to the commit subjects
The project review SHALL record `functional.change` from the `feat` and `fix` commit subjects of its window when `CHANGELOG.md` gives no section items, and the fact MUST name `subjects` as its `source`.

#### Scenario: A repository with neither openspec nor changelog
- **WHEN** a fixture checkout holds no `ok` OpenSpec fact and no `CHANGELOG.md` section items, and its window holds `feat` and `fix` commits
- **THEN** `functional.change` holds those commit subjects and names `subjects` as its `source`
### Requirement: The functional change falls back to the merged pull request titles
The project review SHALL record `functional.change` from the titles of `listing.merged_titles` when no CHANGELOG section item and no `feat` or `fix` commit subject exists, and the fact MUST name `pull_requests` as its `source`, or record status `skipped` with `source` `functional` and a reason when all sources are empty.

#### Scenario: A repository with only pull request titles
- **WHEN** a fixture window holds no CHANGELOG section item and no `feat` or `fix` commit subject, and `listing.merged_titles` gives two merged pull request titles
- **THEN** `functional.change` holds the two titles and names `pull_requests` as its `source`

#### Scenario: All functional change sources are empty
- **WHEN** a fixture window holds no CHANGELOG section item, no `feat` or `fix` commit subject, and no merged pull request title
- **THEN** `functional.change` has status `skipped`, `source` `functional`, and a non-empty reason
### Requirement: The complexity rank is skipped when lizard reads no hot file
The project review SHALL keep churn order on `git.hotspots` and MUST record `lizard.complexity` as `skipped` with a reason when the window has hot files and lizard reads none of them, while empty hot files stay `ok` with `[]`, and `render_review` MUST show that skipped reason.

#### Scenario: A Shell-only repository
- **WHEN** a fixture window holds only Shell hot files
- **THEN** `complexity_fact` gives `status` `skipped` with a reason stating no hot file is readable by lizard, `git.hotspots` keeps the churn rank, and `render_review` includes that reason
