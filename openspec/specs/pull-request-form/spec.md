# pull-request-form Specification

## Purpose
The body of a pull request that this repository generates, built in one module: the delivery body, which holds one closing reference, and the plan body, which closes nothing; the command `devops pr describe`, which builds a title and a body; and the check of `devops pr create`, which refuses a plan body that breaks the plan form. The check `Semantic PR title` judges the title with commitizen. Nothing in this capability cuts a text.

## Requirements

### Requirement: A plan body is built and checked in one module
`pull_form` SHALL build the body of a plan pull request with `build_plan_body`: the text, the line `Plans #<issue>`, the line `Change:` with the active change folder, in the order that `plan_body_problems` judges. The builder SHALL raise `ValidationError` with every problem when the body breaks the plan form, and SHALL NOT cut the text.

#### Scenario: A plan body in the form
- **WHEN** the builder gets a text of 100 characters, issue 42 and the folder `openspec/changes/42-x`
- **THEN** it returns a body that has the line `Plans #42` and the line ``Change: `openspec/changes/42-x/` ``, and `plan_body_problems` finds no problem

#### Scenario: A text that is a placeholder
- **WHEN** the builder gets the text `placeholder`
- **THEN** it raises `ValidationError`, and the message says that the body is a placeholder

#### Scenario: A text that closes an issue
- **WHEN** the builder gets a text that holds `Closes #7`
- **THEN** it raises `ValidationError`, and the message says that a plan closes no issue

### Requirement: devops pr create opens a pull request from the branch it is given
`devops pr create` SHALL take `--head` (`-H`), the branch that holds the commits of the pull request, and SHALL give it to `gh pr create` and to the REST fallback. Without `--head`, both SHALL use the branch of the checkout.

#### Scenario: A pull request in another repository
- **WHEN** `devops pr create --title 'feat(pr): x' --repo example/infra --head feat/19-x` runs in a checkout of another repository
- **THEN** the `gh pr create` command holds `--head feat/19-x` and `--repo example/infra`

#### Scenario: The REST fallback
- **WHEN** `gh pr create` fails, `--head feat/19-x` is given, and the checkout is on `main`
- **THEN** the fallback looks for an open pull request of `example:feat/19-x` and posts `head=feat/19-x`

### Requirement: The plan body limit measures the text above Plans
The plan form check SHALL measure only the text above the `Plans` line, with the whitespace at its start and at its end removed, against the 1,000-character limit, and the problem of a body over the limit SHALL name that text. The room of a plan text SHALL be the whole limit, so a text of 1,000 characters builds a plan body.

#### Scenario: A plan body at the limit above Plans
- **WHEN** the text above `Plans` has 1,000 characters and the `Plans` and `Change:` lines add 120 characters
- **THEN** the plan form check reports no problem, and the room of the plan text is 1,000 characters

#### Scenario: A plan body over the limit above Plans
- **WHEN** the text above `Plans` has 1,001 characters and the `Plans` and `Change:` lines add 120 characters
- **THEN** the plan form check reports one problem, and its text names the text above `Plans`, the length 1001 and the limit

#### Scenario: A plan body in the room of its text
- **WHEN** the builder gets a text of exactly the room that the plan form gives
- **THEN** it returns the body with no problem, and one more character is refused

### Requirement: Each reader takes the marker line by one rule
The plan form check, the measure of the body limit and the grounding of a plan SHALL take a line as the `Plans` line by one rule. The rule takes a line that is `Plans #<issue>` when the whitespace at its ends is removed. The issue SHALL have ASCII digits only, because GitHub links no other digit. The form check SHALL count each line that the rule takes, so a second such line is a problem.

#### Scenario: A padded Plans line above the Plans line
- **WHEN** a plan body has a text of 58 characters, then `Plans #5020` with a space at its end, a text of 2,000 characters, the line `Plans #5020` and the `Change:` line
- **THEN** the plan form check finds one problem, and its text names the single line `Plans #5020`

#### Scenario: A Plans line with whitespace at its ends
- **WHEN** a plan body has the line `Plans #3215` with a space at its end, or with a tab at its start
- **THEN** the plan form check, the grounding of a plan and the measure each take that line as the `Plans` line

#### Scenario: A Plans line with digits that are not ASCII
- **WHEN** a plan body has the line `Plans #` with the full-width digits of 3215
- **THEN** no reader takes that line as the `Plans` line, and the plan form check finds the problem of the missing `Plans` line

### Requirement: PR create and edit read body text from --body-file or stdin
`devops pr create` and `devops pr edit` SHALL accept `--body-file` / `-F` (`typer.FileText`) to read the pull request body as UTF-8 text from a file path or from standard input when `-` is given, and pass that text to `gh` via `--body`.

#### Scenario: Dry run reads file body for pr create and pr edit
- **WHEN** `devops pr create --title 'feat(pr): x' --body-file body.md --dry-run` or `devops pr edit 12 --body-file body.md --dry-run` runs
- **THEN** the planned `gh` argv carries `--body` with the file's text and sends 0 requests

#### Scenario: Standard input body via dash
- **WHEN** `devops pr create --title 'feat(pr): x' --body-file - --dry-run` or `devops pr edit 12 --body-file - --dry-run` reads text from standard input
- **THEN** the planned `gh` argv carries `--body` with that standard input text

### Requirement: --body and --body-file are mutually exclusive and missing files fail with exit code 2
`devops pr create` and `devops pr edit` MUST refuse `--body` together with `--body-file` by exiting with code 2 and naming both options, and MUST exit with code 2 naming `--body-file` without printing file text when the path does not exist.

#### Scenario: Both body flags specified
- **WHEN** `--body x` and `--body-file f` are both passed
- **THEN** the command exits 2 and names both `--body` and `--body-file`

#### Scenario: Missing body file path
- **WHEN** `--body-file missing.md` names a file that does not exist
- **THEN** the command exits 2 and names `--body-file`

### Requirement: Delivered issue closing keyword is dropped
`devops pr describe` SHALL drop a closing keyword clause that names the delivered issue from the proposal `Why` text and keep the remaining text with one `Closes #<issue>` line in the body.

#### Scenario: Why holds a closing clause for the delivered issue
- **WHEN** a test runs `devops pr describe 5434 --summary "set the pod overhead of RuntimeClass gvisor"` on a proposal whose `Why` holds `This change sets the overhead and closes #5434.`
- **THEN** the command exits 0, and the body holds `This change sets the overhead.` and one `Closes #5434`

### Requirement: The delivery body builder refuses a second closing reference
`build_body` SHALL return the why, the line `Closes #<issue>`, the line `Change:` when a change folder is given, and each attribution paragraph, with no text cut. It SHALL raise `ValidationError` when the why or an attribution paragraph holds a closing keyword before an issue reference.

#### Scenario: A body with its parts
- **WHEN** a body is built from a text, an issue, a folder and two attribution paragraphs
- **THEN** the body is the text, `Closes #<issue>`, the `Change:` line and the two paragraphs, each after a blank line

#### Scenario: A body with no change folder
- **WHEN** a body is built with no folder
- **THEN** the body is the text and `Closes #<issue>`

#### Scenario: A text that closes another issue
- **WHEN** the why or an attribution paragraph holds `fixes #1` and the issue is 3198
- **THEN** the builder raises `ValidationError`, and its message says that the body closes 2 issues

### Requirement: devops pr describe prints the pull request of an issue
`devops pr describe <issue> --summary <text>` SHALL print a title, a blank line and a body. The title SHALL have the type and scope of the issue title and `<text>`, with no scope when it is over 72 characters. The body SHALL be `--why` or the `Why` of the proposal, `Closes #<issue>`, the `Change:` line with the archive folder (today when not archived) and each `--attribution`.

#### Scenario: A change that is not archived
- **WHEN** issue 1 is an item titled `feat(pr): build the form` and its change folder `openspec/changes/1-form/` has a section `Why`
- **THEN** the output is `feat(pr): <summary>`, a blank line, the why, `Closes #1`, and the `Change:` line with `openspec/changes/archive/<today>-1-form/`
- **AND** stderr names the date of today

#### Scenario: An archived change
- **WHEN** the change of issue 1 is in `openspec/changes/archive/2026-11-02-1-form/`
- **THEN** the `Change:` line names that folder, and stderr is empty

#### Scenario: The why option
- **WHEN** `--why "A shorter reason, here."` is given
- **THEN** the body holds that text and not the section of the proposal

#### Scenario: Attribution paragraphs
- **WHEN** `--attribution` is given twice
- **THEN** the output ends with the `Change:` line, a blank line, the first value, a blank line and the second value

#### Scenario: A dry run of describe
- **WHEN** `devops pr describe 1 --summary "a summary" --dry-run` runs
- **THEN** the output lists a read of `repos/<repo>/issues/1`, and the command opened no roadmap store

### Requirement: devops pr describe refuses an input that gives no pull request
`devops pr describe` SHALL exit 1, print the reason to stderr and print nothing to stdout when: the summary gives no title on one line of at most 72 characters; the issue title has no Conventional Commit type; the proposal has no section `Why`; the text of the proposal holds a closing keyword for an issue other than the delivered issue; the issue has no change folder, or more than one; or the number is no item of the roadmap.

#### Scenario: A summary that is too long
- **WHEN** the summary gives a title over 72 characters with no scope too
- **THEN** the exit status is 1, stdout is empty, and stderr names the limit 72

#### Scenario: A proposal with no why
- **WHEN** the proposal has no section `Why`
- **THEN** the exit status is 1 and stderr names the proposal and the option `--why`

#### Scenario: A why that closes an issue
- **WHEN** the section `Why` says `This closes #7` for issue 1
- **THEN** the exit status is 1 and stderr names the closing keyword

#### Scenario: No change folder
- **WHEN** the issue has no folder under `openspec/changes/` and none in the archive
- **THEN** the exit status is 1 and stderr names the issue

#### Scenario: Not an item
- **WHEN** the number is no item of the roadmap
- **THEN** the exit status is 1 and stderr says that the issue is no item

### Requirement: devops pr create checks no title and no delivery body
`devops pr create` and `devops pr edit` SHALL send the title as given. `devops pr create` SHALL open each pull request whose title is no plan title as a draft, whatever its body is.

#### Scenario: A delivery with any text
- **WHEN** `devops pr create` is given the title `A plain title` and an empty body
- **THEN** it sends the create request with `--draft`, and stderr is empty

### Requirement: devops pr create checks a plan body in a repository with OpenSpec
Where the base branch of the target repository holds `openspec/config.yaml`, `devops pr create` SHALL judge the body of a pull request whose title is a plan title with the plan form, and exit 1 on a problem before it opens anything. A read of the file that fails for another reason than a missing file SHALL stop the command with exit 1 and the error.

#### Scenario: A repository without OpenSpec
- **WHEN** the default branch of the repository that `--repo` names has no `openspec/config.yaml`, and a plan body has no `Plans` line
- **THEN** the command sends the create request with `--draft` and the body as given

#### Scenario: A repository with OpenSpec
- **WHEN** the default branch holds `openspec/config.yaml`, and a plan body has no `Plans` line and no `Change:` line
- **THEN** the exit status is 1, no create request is sent, and stderr names both lines

### Requirement: A dry run checks a plan body without a request
`devops pr create --title <title> --dry-run` SHALL judge a plan body only when `--repo` is not given and the checkout holds `openspec/config.yaml`, and SHALL send no request and open no roadmap store.

#### Scenario: A dry run of a refused plan
- **WHEN** a dry run in a checkout with `openspec/config.yaml` has a plan title and a body with no `Plans` line
- **THEN** the exit status is 1, and the command opened no roadmap store

### Requirement: A plan body holds its Plans line and closes nothing
The plan form SHALL be: the text, exactly one line `Plans #<issue>` that names the issue of the title, no closing reference, and a `Change:` line with the active change folder of the same issue. The form SHALL ask a plan body for no `Closes` line.

#### Scenario: A plan body in the form opens a draft
- **WHEN** the title is `docs(spec): plan #3236 revise scope` and the body has the line `Plans #3236` and the line `Change: \`openspec/changes/3236-x/\``
- **THEN** the command opens a draft pull request

#### Scenario: A plan body that closes its issue opens nothing
- **WHEN** the body of that plan has the lines `Plans #3236` and `Closes #3236`
- **THEN** the command prints that a plan closes no issue and opens nothing

### Requirement: A plan text that ends with a cut mark is refused
`plan_body_problems` SHALL name a problem when the text above `Plans` ends with `...` or `…`, and `build_plan_body` SHALL raise `ValidationError` that names it. The rule SHALL read the text as given and SHALL cut nothing.

#### Scenario: A cut plan text
- **WHEN** a plan body is built with a text that ends with `...`
- **THEN** `build_plan_body` raises `ValidationError` with no body returned

### Requirement: The plan checks measure one text
The plan form check SHALL give the body limit the text of one function. That text SHALL end at the first line that is `Plans #<issue>` when the whitespace at the ends of that line is removed. The whitespace at the start and at the end of the text SHALL NOT count.

#### Scenario: A plan body that starts with a blank line
- **WHEN** a plan body starts with a blank line, then a text of 1,000 characters, the `Plans` line and the `Change:` line
- **THEN** the plan form check finds no problem of the length

#### Scenario: A Plans line with a space at its end
- **WHEN** a plan body has a text of 1,000 characters, then the line `Plans #<issue>` with a space at its end, and the `Change:` line
- **THEN** the plan form check finds no problem of the length, and the measured text is the text of 1,000 characters

### Requirement: Branch infers missing issue in pr describe
`devops pr describe` SHALL infer `<issue>` from the active git branch via `issue_of_branch` when `<issue>` is omitted and the branch matches `<type>/<issue>-<slug>`, printing `Issue: #<issue> (from the branch name)` to stderr. An explicit `<issue>` argument SHALL take precedence with no branch-name stderr line, and any other branch SHALL exit 2 with `Missing argument`.

#### Scenario: Branch infers issue and explicit issue overrides
- **WHEN** `devops pr describe --summary "x" --dry-run` runs on `fix/123-some-slug` without `<issue>` and again with explicit `456`
- **THEN** the omitted run uses issue `123` with `Issue: #123 (from the branch name)` on stderr, the explicit run uses issue `456` without that stderr line, and branch `wip-123` with omitted `<issue>` exits 2 containing `Missing argument`

### Requirement: pr describe supports JSON and plain formats with documented layout
`devops pr describe` SHALL expose `--format` (`DescribeFormat`: `plain` default, `json`), writing `{"title": ..., "body": ...}` under `--format json`, keeping plain output unchanged (`<title>\n\n<body>`), and documenting `"Line 1 is the title. Line 2 is empty. The body starts on line 3."` in `HELP.pr.describe`.

#### Scenario: JSON format and help layout validate
- **WHEN** `devops pr describe 1 --summary "x" --format json` and `devops pr describe --help` run
- **THEN** `--format json` emits JSON with exact keys `title` and `body`, plain output keeps zero field labels, and `--help` contains `"Line 1 is the title. Line 2 is empty. The body starts on line 3."`

### Requirement: pr describe rejects pull request numbers
`describe_pull` SHALL raise `ValidationError` naming the issue form when `store.item(issue)` is `None` and `store.pull_title(issue)` reports a pull request number, causing `devops pr describe` to exit 1 cleanly.

#### Scenario: Pull request number exits 1 with issue hint
- **WHEN** `devops pr describe` receives a pull request number
- **THEN** the command exits 1 and writes an error message to stderr naming pull request vs issue number form

### Requirement: A plan body may mark a breaking change
`plan_body_problems` SHALL name no problem for the words `BREAKING CHANGE` in a plan body, and `build_plan_body` SHALL return a body that holds them, because the project marks a breaking change with a `!` or a `BREAKING CHANGE:` footer. No setting of a repository SHALL turn a refusal of the words on.

#### Scenario: A plan text with a breaking change footer
- **WHEN** `build_plan_body` builds a plan body for issue 3215 from a text that holds `BREAKING CHANGE: a caller must pass the new required input.`
- **THEN** it returns a body that holds that text, and `plan_body_problems` finds no problem

#### Scenario: devops pr create with the words
- **WHEN** `uv run devops pr create --title 'docs(spec): plan #3215 revise scope' --dry-run` runs with a plan body that holds `BREAKING CHANGE:`, in a repository that has `openspec/config.yaml`
- **THEN** the command does not exit 1 for the words, and its output names no `BREAKING CHANGE` problem

### Requirement: A Refs footer line of the final paragraph is a problem

`refs_footer_problems` SHALL return one problem for each line of the final paragraph of a pull request body whose text, with the whitespace at its ends removed, starts with `Refs #` and an issue number. It SHALL return no problem for a `Refs #` line in an earlier paragraph, and none for a final paragraph that holds no such line.

#### Scenario: A Refs footer in the final paragraph

- **WHEN** `refs_footer_problems` reads a body whose final paragraph is the line `Refs #123`
- **THEN** it returns one problem, and that problem holds the line `Refs #123` and names the closing reference that release-please writes from it

#### Scenario: A Refs line in an earlier paragraph

- **WHEN** the body holds the line `Refs #123` in a paragraph above its final paragraph
- **THEN** `refs_footer_problems` returns no problem

#### Scenario: A final paragraph that closes an issue

- **WHEN** the final paragraph of the body is the line `Closes #123`
- **THEN** `refs_footer_problems` returns no problem

#### Scenario: Two footer lines of the final paragraph

- **WHEN** the final paragraph of the body holds the lines `Refs #123` and `refs #456`
- **THEN** `refs_footer_problems` returns two problems, one for each line

#### Scenario: A reference with no issue number

- **WHEN** the final paragraph of the body is the line `Refs #<n>`
- **THEN** `refs_footer_problems` returns no problem

### Requirement: The placeholder rule reads the first word of a text
`is_placeholder` in `src/devops_cli/roadmap/pull_form.py` SHALL refuse a text whose first word is one of the words of `_PLACEHOLDER_LEAD_WORDS`, whatever follows it. It SHALL read that word after the characters of `_PLACEHOLDER_EDGES` are removed from the start of the text and from the two ends of the word, and without case. It SHALL keep the whole-text rule of `_PLACEHOLDERS` and the lead `not yet:`. `ReplyText` SHALL refuse each such text with the type `placeholder_text`.

#### Scenario: A stub of one more word
- **WHEN** `is_placeholder` gets `Placeholder reason.`, `Placeholder evidence.` or `Placeholder with different words.`
- **THEN** the call returns `True`, and `ReplyText` refuses the text with the type `placeholder_text`

#### Scenario: A stub with leading punctuation and capital letters
- **WHEN** `is_placeholder` gets `- PLACEHOLDER value.` with 2 spaces and no other text before the dash
- **THEN** the call returns `True`

#### Scenario: A sentence that uses the word after its first word
- **WHEN** `is_placeholder` gets `The placeholder of the template stays in the body.`
- **THEN** the call returns `False`, and a `ReplyText` with that text validates

#### Scenario: A real text that starts with an entry of the fixed list
- **WHEN** `is_placeholder` gets `Draft the release notes`, `Ignore the pending items`, `None of the tests pass.`, `Test results show a pass.`, `- [x] The test passes.`, `x is None when the file is empty`, `Y axis has no unit`, `N/A: the change adds no tool` or `bar chart loses its labels`
- **THEN** the call returns `False`, because the first word of each of these texts is an entry of `_PLACEHOLDERS` that `_PLACEHOLDER_LEAD_WORDS` does not hold

#### Scenario: A text that is an entry of the fixed list
- **WHEN** `is_placeholder` gets `placeholder` or `none`
- **THEN** the call returns `True`, as the whole-text rule gives
