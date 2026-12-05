# roadmap-release-comments Specification

## Purpose
What the roadmap Service says on an issue about the release that carries it: one comment when the release is out, one when the images of the release run in the cluster, and no write to a release, a tag or a file.

## Requirements

### Requirement: A release comments its version once on each closed issue it carries
The row `release_comments` SHALL post the comment `Released in <tag>` once on each closed issue that a pull request of a release closes. The pull requests are the numbers `(#N)` in the body of the release. The issues are the numbers after `Closes`, `Fixes` or `Resolves` at the start of a line in the body of each pull request. An open issue and a pull request get no comment.

#### Scenario: A release with two closed issues
- **WHEN** a release `v1.0.0` names pull requests 11 and 12, the body of 11 holds `Closes #101`, the body of 12 holds `Fixes #102`, and issues 101 and 102 are closed
- **THEN** issue 101 and issue 102 each hold exactly one comment that starts with `Released in v1.0.0`

#### Scenario: A second round on the same release
- **WHEN** the row runs again on the same release
- **THEN** the row posts no comment

#### Scenario: A changelog without a closing text
- **WHEN** the body of the release names `(#11)` and holds no word `closes`, and the body of pull request 11 holds `Closes #101`
- **THEN** issue 101 gets the comment

#### Scenario: An open issue and a pull request
- **WHEN** the body of a pull request holds `Closes #103` for an open issue and `Closes #104` for a pull request
- **THEN** neither number gets a comment

### Requirement: A marker makes each comment once
The comment `Released in <tag>` SHALL start with the line `<!-- devops roadmap release <tag> released -->`. The row SHALL post none on an issue that holds a comment with that line. The ledger `release_comments.json` beside `schedule.json` SHALL only save requests: a missing ledger reads as empty, and one that exists and cannot be read SHALL fail the row and name the file.

#### Scenario: The ledger is lost
- **WHEN** the comments exist, the ledger file does not, and the row runs
- **THEN** the row reads the comments of each issue, posts none, and writes the ledger

#### Scenario: A release that the ledger holds as done
- **WHEN** the ledger holds both flags of a release as done
- **THEN** the round sends the request for the list of releases and no request for that release

#### Scenario: A ledger that cannot be read
- **WHEN** the ledger file holds text that is not JSON
- **THEN** the row fails and the message names the file

### Requirement: The row takes the releases of the last 12 hours
The row SHALL read the 30 newest releases and take those that are published within 12 hours of the round and are neither a draft nor a prerelease. A release outside that window SHALL get no comment, and the ledger SHALL drop its entry. A draft with no publication time SHALL get no comment and SHALL stop no comment of another release.

#### Scenario: Old, draft and prerelease
- **WHEN** the list holds a release of 13 hours ago, a draft and a prerelease
- **THEN** the row reads no pull request for them and posts no comment

#### Scenario: A draft with no publication time
- **WHEN** the list holds a draft whose `published_at` is null and a release `v1.0.0` of 2 hours ago
- **THEN** each closed issue of `v1.0.0` gets its comment, the draft gets none, and the ledger holds no entry for the draft

### Requirement: Live since waits for both digests
The row SHALL post `Live since <time>` on an issue of a release only when Deployment `roadmap-service` runs the digest that the tag of the release names for the `service` image and CronJob `devops-cli-runner` runs the digest for the `runner` image. The time is the time of the round in UTC to the minute. The comment SHALL start with the line `<!-- devops roadmap release <tag> live -->`, and the row SHALL post it once.

#### Scenario: Only the Service image has rolled
- **WHEN** the Deployment runs the digest of the release and the CronJob runs an older one
- **THEN** the row posts no `Live since` comment

#### Scenario: Both images have rolled
- **WHEN** both digests are the digests of the release
- **THEN** each closed issue of the release holds exactly one `Live since` comment with the time of the round

#### Scenario: A second round
- **WHEN** the row runs again after the comments
- **THEN** the row posts no comment

### Requirement: A newer release that runs makes an older release live
When the cluster runs the digests of a release of the list, the row SHALL treat that release and every older release of the list as live, and SHALL post the same time on their issues. A release newer than the one that runs SHALL get no `Live since` comment.

#### Scenario: Two releases and the newer one runs
- **WHEN** releases `v1.0.0` and `v1.1.0` are in the window and the cluster runs the digests of `v1.1.0`
- **THEN** the issues of both releases each hold one `Live since` comment

#### Scenario: Two releases and the older one runs
- **WHEN** the cluster runs the digests of `v1.0.0`
- **THEN** only the issues of `v1.0.0` get `Live since`

### Requirement: A failed read stops no comment of the round
A failed read of the cluster or of the registry SHALL post no `Live since` comment and SHALL NOT stop the `Released in` comments of the round. After both passes the row SHALL fail once and name each release that it could not check.

#### Scenario: The cluster does not answer
- **WHEN** the read of the Deployment raises `ClusterJobError`
- **THEN** the `Released in` comments are posted, no `Live since` comment is posted, and the row fails and names the release

### Requirement: The row writes no release, tag or file
The row SHALL send only reads and issue comments to GitHub. It SHALL write no release, tag, branch, label or file of the repository, and it SHALL need no clone.

#### Scenario: The requests of a round
- **WHEN** a test records the requests of a round that posts both comments
- **THEN** each request is a GET or a POST to the comments of an issue, and the row has `needs_clone` false

### Requirement: A missing tag of a new release is not yet
The row `release_comments` SHALL treat an HTTP 404 for the `service` or the `runner` tag of a release that is less than 20 minutes old as not yet built, with no failure. The row SHALL skip that release in the round, SHALL continue with the older releases of the window, and SHALL read the release again in a later round. A skipped release SHALL get no `Live since` comment and SHALL stay not done in the ledger.

#### Scenario: A 404 on a release younger than the limit
- **WHEN** a round reads the `service` tag of a release that is 5 minutes old and the registry answers HTTP 404
- **THEN** the round raises nothing and the release gets no `Live since` comment

#### Scenario: A 404 on the runner tag
- **WHEN** a round reads the `runner` tag of a release that is 5 minutes old, the registry answers HTTP 404, and the `service` tag has a digest
- **THEN** the round raises nothing and the release waits for a later round

#### Scenario: New release missing, older release live
- **WHEN** the registry answers HTTP 404 for the newest release, which is 5 minutes old, and holds both digests of an older release that the cluster runs
- **THEN** the older release gets its `Live since` comment in the same round

#### Scenario: The images are pushed in a later round
- **WHEN** a later round finds both digests of the release and the cluster runs them
- **THEN** the release gets its `Live since` comment

#### Scenario: Three rounds with the same 404
- **WHEN** the `release_comments` row runs 3 times while the newest release is less than 20 minutes old and its tag gives HTTP 404
- **THEN** each round ends without a failure and the row is not suspended

### Requirement: A missing tag of an older release and other read errors fail
The row SHALL fail with `RoadmapRunError` for an HTTP 404 on a tag of a release that is 20 minutes old or older. The row SHALL fail for each other registry status, also on a release younger than 20 minutes.

#### Scenario: A 404 on a release at the limit
- **WHEN** a round reads the `service` tag of a release that is 20 minutes old and the registry answers HTTP 404
- **THEN** the row raises `RoadmapRunError` that names the release

#### Scenario: HTTP 500 on a new release
- **WHEN** a round reads the `service` tag of a release that is 5 minutes old and the registry answers HTTP 500
- **THEN** the row raises `RoadmapRunError` that names the release

### Requirement: A published release delivery comments at once
A `release` `published` delivery SHALL run the update scoped to it on the lane of the `release_comments` row before the next round of the row. The update SHALL build its release from the delivery, post `Released in <tag>` once on each closed issue of the release, and set the `released` flag of the tag in the ledger `release_comments.json`. It SHALL post no `Live since <time>` comment.

#### Scenario: The scoped update comments the closed issue
- **WHEN** a test runs the scoped `release` update with a fake store, the release tag `v1.2.3` and a release body that names issue 123
- **THEN** issue 123 holds one comment whose first line is the `released` marker of `v1.2.3`, and the ledger `release_comments.json` holds `released` true for `v1.2.3`

#### Scenario: A second delivery posts no comment
- **WHEN** a test runs the scoped `release` update twice for the tag `v1.2.3` with a fake store
- **THEN** issue 123 holds one comment whose first line is the `released` marker, and the ledger `release_comments.json` holds `released` true for `v1.2.3`

#### Scenario: The scoped update posts only the released marker
- **WHEN** a test runs the scoped `release` update for a published release
- **THEN** the fake store holds no comment whose first line is the `live` marker

### Requirement: The release_comments row checks cluster images only for their repository
`_run_release_comments_adapter` SHALL check cluster Deployment and CronJob digests and query the OCI registry for `Live since <time>` comments only when the repository matches the repository named in `CONST_ROADMAP_RELEASE_IMAGE_PREFIX` (`dan-petty/devops-cli`). For every other repository, the round SHALL call `comment_releases` with `roll=None` and `client=None` so it posts `Released in <tag>` comments and updates `release_comments.json` with no cluster or registry request.

#### Scenario: An unrelated repository skips cluster and registry digest checks
- **WHEN** `run_release_comments_adapter` runs for `dan-petty/devtools` with a release published two hours before the round, an empty `RegistryFake`, and an empty `FakeCluster`
- **THEN** the closed issue referenced by the release receives one `Released in <tag>` comment and no `Live since` comment, `release_comments.json` records `released` true and `live` false, `web.sent` holds no registry request, and the round raises no error

#### Scenario: The image repository keeps cluster and registry digest checks
- **WHEN** `run_release_comments_adapter` runs for `dan-petty/devops-cli` with matching cluster Deployment and CronJob digests and matching `RegistryFake` manifests
- **THEN** the closed issue referenced by the release receives both its `Released in <tag>` and `Live since <time>` comments
