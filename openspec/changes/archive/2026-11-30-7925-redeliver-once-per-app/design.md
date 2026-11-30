# Design

## Decisions
- **The first repository of `service.repos` owns the round** (`_run_redeliver_adapter`, `src/devops_cli/roadmap/run.py`). The Service runs one lane for each row of each repository, and one pod holds the rows, so one owner gives one round with no lock and no new state.
- **The ledger path does not change.** The owner reads the file that the earlier release wrote, so the change needs no migration code.
- **The `token` of `rest()` is a function** that `SessionGitHubAPI._request` calls after the wait of each attempt, at the place where it already reads the installation token. One path serves the first attempt and each resend.
- **One refused attempt is logged and raised after the last attempt**, so the row still fails and nothing is lost. The ledger is saved before the first attempt, and an attempt does not change it.

## Rejected alternatives
- **One ledger in the state directory of the Service, run by each repository:** the 9 lanes of the row run at the same time, so it needs a lock, a time stamp of the last round and code that moves the earlier ledger (`service_jobs` makes one worker for each lane of each repository).
- **A new JWT before each call of `rest()`:** `SessionGitHubAPI._request` paces and resends after the call, and each rate limit wait can last 300 s (`DEFAULT_GH_SECONDARY_MAX_CAP`), with 2 resends (`DEFAULT_GH_MAX_RETRIES`). The test of a resend after 11 minutes got HTTP 401 with a JWT signed before the first attempt.
- **A longer JWT:** GitHub accepts at most 10 minutes (`exp`, 600 s in `gidgethub.apps.get_jwt`).
- **Continue after a 401:** the Service stops each job on a refused identity (`identity_refused`, #2161), so a later attempt would only repeat the refusal.
