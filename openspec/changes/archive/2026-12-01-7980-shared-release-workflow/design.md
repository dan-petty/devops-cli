# Design

## Decisions

- **The template owns `release.yml`, and this repository owns `publish.yml`.** One run creates the release and publishes it, so the trigger, the order, the credentials and the rerun stay in one run (design B of #7980).
- **`publish.yml` repeats the `env` of the old release workflow.** A called workflow does not get the `env` of its caller.
- **Each job with `needs` states its condition: `!cancelled()` and `result == 'success'` for each needed job.** The template calls `publish.yml` also when the release job fails after it reports a release. With no status function, GitHub adds `success()`, and the GitHub docs say that `failure()` reads each ancestor job. No run shows what `success()` reads in a called workflow after a failed job of the caller. The condition gives the same result in each case, and in a run whose release job passed it equals the old rule. A matrix has the result `failure` when one of its jobs fails: in run 46544238214 of `ci.yml`, shard 5 of 6 failed, the other shards passed, and the job that needs them read `failure`.
- **The job `Upload Release Assets` keeps its name.** A run shows it as `Publish / Upload Release Assets`.
- **`devops ci job-time` reads the new names only.** Releases are frequent, so ten runs with the new names exist soon after the merge.
- **ADR 0013 gets one `Fact out of date` line.** The decision stays. The README of the ADR directory lets an accepted record change only by such a line.

## Rejected alternatives

- **A publish workflow that a tag starts.** Each credential that can push a tag could then start a publication (#7980, design A).
- **This repository owns `release.yml`.** The template then no longer moves the caller, against one owner for each file (`templates/README.md` of the library; #7980, design C).
- **No condition on the jobs with `needs`.** The scratch publish workflow of the library had no such job (`zz-publish.yml` at commit `aad3a603b5664fc3da391a40e6ab6f9a91ffb788`), so no run shows that they start after a failed release job. A skipped `Verify` job would leave its image with no tag and the release a draft.
- **`job-time` also reads the old job names.** The command would hold two name lists for less than one day of releases: `devops gh api repos/:owner/:repo/releases` shows more than ten releases a day.
- **A check of its own that compares the permission answer with the jobs.** The `actionlint` row covers it: with each of the five permissions of the answer removed or lowered in a scratch copy, `actionlint` 1.17.1 exits 1 and names the job. The library says that `actionlint` 1.7.12 does not report it.
