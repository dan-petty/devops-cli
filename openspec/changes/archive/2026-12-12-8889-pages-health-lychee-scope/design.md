# Design

## Decisions

1. **Scope by the scheme and host, not by the path of the site.** `_is_internal_url` counts a link as internal when its scheme and host are those of the site. The pattern `(?i)^<scheme>://<host>(?:[/?#]|$)` matches the same links, so the internal 404 result stays the same. A Pages host of a user holds the sites of all the repositories of that user. A link to another site of the same host stays internal, as before.
2. **`--include` with `--exclude .*`.** In lychee 0.24.2 an `--include` alone already excludes every link that it does not match. The lychee text says only that an include wins over all excludes. A later lychee version can check the other links when no exclude is set. The explicit `--exclude .*` keeps the scope also then.
3. **Limits as constants of the roadmap jobs.** `CONTRIBUTING.md` puts a limit of a roadmap job in `config/constants.py` with a `CONST_ROADMAP_` name, so `tests/roadmap/test_roadmap_limit_classes.py` classifies it. The request timeout keeps the lychee default of 20 s. Two retries catch a short network fault, and lychee does not retry a 404. The run limit of 900 s is about 50 times the measured run and less than the 7200 s Workflow deadline.
4. **A named error for a run past its limit.** The step catches `subprocess.TimeoutExpired` of the lychee call and raises `ToolExecutionError`. This is the error form of the check tools of `docs-audit`. It gives the tool, what went wrong and the end of the output on one line. The step masks the output before the join and the cut. The command already writes `result=failed` for each error and prints a `DevOpsCLIError` as `Could not audit Pages health`.
5. **Only exit codes 0 and 2 give a report.** The step reads the exit code before the report, as `_tool_json` of `docs-audit` does (#9519). Another exit code, or output that is not a JSON object, is a `ToolExecutionError`, because zero findings close open finding issues in mode `on`. One helper, `_lychee_failed`, makes the error of a run past its limit and of a run with no report.
6. **The home page is the input of the fallback, not its links.** lychee reads each input as a page and checks the links of that page. An input that answers 404 stops lychee with no report, and decision 5 makes that a tool error. So when the sitemap gives no internal page, the step gives lychee the home page, and an internal 404 link of the home page is a finding. The step gives no input when the home page has no internal link, as before.

## Rejected alternatives

- **A GitHub token for lychee.** It makes the github.com checks faster, but the step keeps only internal 404s, so those checks give no result. It also gives a token to a process that reads pages of the web.
- **`--exclude` for each external host.** The list of hosts changes with each page, and a new host makes the run slow again.
- **Only a smaller time limit.** The run then fails sooner, but it still does not end.
