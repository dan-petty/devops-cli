# Proposal: #8889

## Why

The last acceptance criterion of #8889 says that both CronWorkflows end `Succeeded` after the release. The `roadmap-pages-health` run of 2026-12-12T05:00Z failed on the devops-cli repository. The step stopped with `UNEXPECTED_ERROR: ... timed out after 1800.0 seconds` after 30 min.

`_check_404_pages` (`src/devops_cli/roadmap/steps/pages_health.py`) gave lychee the 165 pages of the sitemap with no scope and no limits. lychee checks every link of each input page, and the step then keeps only the 404s of internal links. The CHANGELOG page alone holds 6,623 unique links, and 6,621 of them go to github.com. The pod has no GitHub token, so lychee sent thousands of unauthenticated requests to github.com with its default retries.

The call used the default time limit of `run_subprocess` (`DEFAULT_SUBPROCESS_TIMEOUT_SECONDS`, 1800 s). `TimeoutExpired` is not a `DevOpsCLIError`, so the command printed an unexpected error.

## What Changes

- The lychee argv gets `--include` with a pattern of the scheme and host of the site. It also gets `--exclude .*`. In lychee an include wins over all excludes, so lychee checks only the links that `_is_internal_url` counts as internal and excludes every other link. The internal 404 result stays the same.
- The argv gets `--timeout` from `CONST_ROADMAP_PAGES_HEALTH_LYCHEE_TIMEOUT_SECONDS` (20). It gets `--max-retries` from `CONST_ROADMAP_PAGES_HEALTH_LYCHEE_MAX_RETRIES` (2).
- The call of `run_subprocess` gets `CONST_ROADMAP_PAGES_HEALTH_LYCHEE_RUN_TIMEOUT_SECONDS` (900 s). This is less than the 7200 s deadline of the `roadmap-docs` Workflow.
- A lychee run past its time limit raises a `ToolExecutionError`. The error names lychee, the limit and the masked end of its output. The command prints `Could not audit Pages health: lychee did not finish in 900 s: ...`, exits 1 and writes `result=failed`.
- The step reads the lychee exit code. lychee 0.24.2 exits 0 or 2 with a JSON report on stdout. It exits 1 or 3 with no report when an input or its configuration is bad, for example when one input page answers 404. The step read each exit code, and output that is not a JSON object, as zero findings. In mode `on`, zero findings close the open finding issues. Now another exit code than 0 or 2, or output that is not a JSON object, raises a `ToolExecutionError` that names lychee, the exit code and the masked end of its output.
- When `sitemap.xml` does not answer 200, cannot be read or holds no internal URL, the step gave lychee the internal links of the home page as inputs. A link that answers 404 was then an input that answers 404, so lychee exited 1 with no report. Now the step gives lychee the home page as its one input, when the home page has an internal link. lychee checks the links of the home page and puts an internal 404 in `error_map`, so the 404 gives a page-path group. The requirement "Internal 404 check with lychee" now says this.

## Capabilities

### Modified Capabilities

- `github-pages`: the internal 404 check limits lychee to the links of the site host and to a time limit. A run past the limit, and a run with no report, is a named tool error. With no internal sitemap page, the home page is the one lychee input.

## Impact

- One pages-health run of devops-cli checks 165 pages in about 17 s instead of more than 30 min.
- lychee sends no request to github.com or to another external host, so the step needs no GitHub token for lychee.
- Three new limits of the roadmap jobs in `src/devops_cli/config/constants.py`, with their classes in `tests/roadmap/test_roadmap_limit_classes.py`.

## Feasibility

- The runner image builds FROM devtools 1.13.2, whose `mise.toml` pins lychee 0.24.2. The release binary of lychee 0.24.2 (checksum of the devtools `mise.lock`) ran each proof.
- `lychee --help` of 0.24.2: `--include` gives "URLs to check (supports regex). Has preference over all excludes", `--timeout` defaults to 20 and `--max-retries` to 3.
- A local probe page holds an internal 404, an internal 200 and an external github.com 404. With the scope, lychee put the internal 404 in `error_map` (`"code": 404`). It put the github.com link in `excluded_map`. With no scope, it checked the github.com link too.
- On 2026-12-12 the new argv checked the 165 sitemap pages of the live site in 17.4 s. It found 53,119 links: 8,236 excluded, 44,882 good and 1 internal 404. The old argv did not end in 300 s.
- lychee 0.24.2 ran against a local HTTP server. With an input page that answers 404, lychee exited 1 with 0 bytes on stdout, and the old step gave zero findings. The new step raises `lychee failed (exit code 1): Error: Cannot read input content from URL: status code 404 Not Found ...`.
- The home-page fallback ran with lychee 0.24.2 against a local HTTP server with no `sitemap.xml`, and again with a sitemap of only an external URL. The home page linked to an internal page, an internal 404 and a github.com link. When the step gave lychee the internal links of the home page as inputs, lychee exited 1 with no report and the step raised a `ToolExecutionError`. Now the step gives lychee the home page as its one input. lychee exited 2, and the step gave one group, `/missing.html`.

## Existing Tool Considered

lychee itself has the scope (`--include`, `--exclude`) and the limits (`--timeout`, `--max-retries`), so the change only passes options to it. Another way is a lychee config file. But the step has no file of its own in the runner pod, and the options are four argv words. Cost: about 80k agent tokens and 1.5 hours.
