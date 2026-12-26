# Design

## Decisions
- `status` calls `brain_list` with `limit` 1 and the field `identifier`, and drops the row. It prints no entry, so the row needs no visibility check.
- `status` closes the breaker before its call. The outcome sets the breaker as that of each other call does: an endpoint that is still away opens it again for 60 s, and one that is back serves the next read at once.
- `status` exits 0 when no URL is set, because that is a valid state of a workstation. It exits 1 with the cause when the endpoint is set and gives no usable answer.
- The warning on the private rule file goes to standard error and changes no exit code. `find_gitleaks_domain_config` searches as the hook does: `GITLEAKS_DOMAIN_CONFIG` alone, else the checkout, its main checkout, and the nearest folder above that belongs to the user.
- `export` reads each page before it prints the first line. An outage at page 2 then gives an error and no half export.
- `export` uses the page reader of `brain list`, so the visibility check of the client covers it (#9694, #11659). That check reads the visibility and the scope of the row and does not trust the server. A private session gets the private entries of its repository and of the owner scope.
- `export` takes no `--private-scope`. `search` and `show` take it to read one answer in a public session (#11659). An export is a file, and a file of private entries does not belong in a public checkout.
- `export` gives the record as the store holds it, so a note keeps its repository, its harness, its adapter, its dates and its marks (#11734). It gives entries. The ids for the compare of a push, and the pending proposals, come from `brain list --own-ids` (#11735).
- An export with no entry says so on standard error and exits 0. The list gives an empty page for a repository that the brain does not serve, and an empty file would look like an empty brain. The text is the same when the check dropped an entry.
- The rows of a page stay below 1,000,000 characters. 200 of the largest entries are larger than the 1,310,720 characters of an answer of the endpoint (#11720). The first row always comes, so each page moves the cursor. A cursor that does not move is an error.
- Neither command is an MCP tool. A person reads `status`, and an export is longer than a model can read.

## Rejected alternatives
- One `brain show` for each entry. An export of 200 entries would send 201 requests.
- An export file. The shell writes one, and a file of private entries in a checkout can get into a commit.

## Limits
- The output of `status` holds the domain of the settings. It goes to the terminal only.
- An entry that changes during the export can come in its old or its new form.
