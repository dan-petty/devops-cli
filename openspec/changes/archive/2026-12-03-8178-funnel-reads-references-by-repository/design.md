# Design

## Decisions

- **One rule, at the read of the timeline.** `read_repo_funnel_items` removes each `cross-referenced` event from another repository when it reads the timeline of an item. The two readers of these events, `_collect_cross_ref_prs` and `parse_issue_timeline`, then see the same events, and `pulls_by_number` and `pr_timelines` hold the numbers of one repository.
- **The repository of the item is the name that GitHub gives.** The rule compares `repository_url` of the source with `repository_url` of the item in the issue list. `answered_repository` reads each name, and `RepoRef` compares them.
- **A source that names no repository is compared by its number only.** `answers_request` of `src/devops_cli/github/issue_answer.py` uses this convention for an answer that names no repository, and the rule follows it: when the source or the item names no repository, the source stays. The schema of GitHub requires `repository_url`, so each real source names its repository, and the rule removes each real reference from another repository.

## Rejected alternatives

- **Catch the HTTP 404 and continue.** #8178 forbids it, and it does not correct the wrong data: `test_pull_request_with_the_number_of_an_outside_reference_gives_the_item_no_dates` fails on the base with no HTTP 404, because the repository of the item holds a pull request with the same number.
- **Read the source in its own repository.** A plan pull request and a delivery pull request are always in the repository of their item. `pull_kind` in `src/devops_cli/roadmap/pr_verdict.py` gives each title that is no plan title the kind `delivery`, so a pull request of another repository that names the item would become its delivery pull request.
- **Compare with the configured name `repo.display`.** The GitHub session follows a redirect in the API origin (`src/devops_cli/github/session.py:113`: "follows redirects only within GitHub's API origin"). After a rename of the repository, each answer holds the new name, and a comparison with the old configured name would remove each reference with no error.
- **Remove a source that names no repository.** No answer of GitHub is without the name, so this rule and the selected rule give the same report. This rule differs from `answers_request`, and it removes each reference with no message when an answer holds no name. It also makes the tests of the command name a repository in each answer.
- **Read the items through one GraphQL search.** It decreases the run time, which #8178 excludes. `_SEARCH_QUERY` in `src/devops_cli/roadmap/pr_verdict.py` shows the form.
