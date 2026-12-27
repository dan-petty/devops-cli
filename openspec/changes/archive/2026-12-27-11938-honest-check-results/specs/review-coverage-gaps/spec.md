## ADDED Requirements

### Requirement: A review report calls its result clean only with no gap
The report of a review with no reportable finding SHALL call its result clean or a pass only when a static analyzer ran, no analyzer has a gap and no file was skipped. An analyzer has a gap when it is not installed, failed, failed on some of its files or reported a coverage gap. An analyzer with no file to read has none. The words SHALL NOT change the exit code of the review.

#### Scenario: Each analyzer ran
- **WHEN** Bandit ran, Trivy had no file to read, no file was skipped, and the report has no finding
- **THEN** the summary table says `0 findings (Clean)`, and `review.md` says that the review is a pass

#### Scenario: One analyzer failed
- **WHEN** Bandit ran, Gitleaks failed, and the report has no finding
- **THEN** `review.md`, the findings line and the summary table do not call the result clean or a pass

### Requirement: A review report with no finding names what the review left unchecked
When the report of a review with no reportable finding does not call its result clean, `review.md`, the findings line of the terminal and the summary table of the terminal SHALL each say that no static analyzer ran, when none did. They SHALL name each analyzer with a gap and its state, and give the number of skipped files.

#### Scenario: A host that cannot start the sandbox
- **WHEN** a review runs on a host whose kernel refuses bubblewrap a user namespace, and reports no finding
- **THEN** the findings line and the summary table say `No static analyzer ran.`, name each analyzer that had a file to read with the state `coverage gap`, and do not hold the word `clean`

#### Scenario: A review in a runner pod
- **WHEN** a review runs in the pod of a runner Job, where no scanner starts, and reports no finding
- **THEN** the findings line and the summary table say `No static analyzer ran.` and do not hold the word `clean`

#### Scenario: An analyzer that failed on one file
- **WHEN** Bandit has the state `ran; 1 of 3 files failed`, and the report has no finding
- **THEN** `review.md`, the findings line and the summary table say `Static analyzers with a gap: Bandit (ran; 1 of 3 files failed).`

#### Scenario: A skipped file
- **WHEN** Bandit ran, pre-analysis could not read one file, and the report has no finding
- **THEN** `review.md`, the findings line and the summary table say `1 file(s) skipped.`

#### Scenario: The static scan is off
- **WHEN** the static scan stage of the review is off, and the report has no finding
- **THEN** `review.md`, the findings line and the summary table say `No static analyzer ran.`

### Requirement: An analyzer that scanned no file did not run
A review starts Kube-linter, Pluto and Trivy once for each file. When none of these scans failed, the state of the analyzer SHALL be the worst one of its files: a coverage gap, else `not installed`, else `ran`. The table of static analyzers SHALL give the reason of a coverage gap, and the coverage table SHALL give the state on the row of each file.

#### Scenario: A tree that declares no Kubernetes version
- **WHEN** a review scans two manifests of a tree with no `kubernetes_version` in `.devops/review.toml`
- **THEN** the table of static analyzers gives Pluto a coverage gap with the reason `missing review.kubernetes_version in .devops/review.toml`, and the coverage table gives that gap on the row of each manifest

#### Scenario: Trivy is not installed
- **WHEN** a review scans a Dockerfile, and no directory of PATH holds Trivy
- **THEN** both tables say that Trivy is `not installed`

### Requirement: A review report says when it looked up no dependency or no network reference
When a review looked up no dependency at OSV.dev, `review.md` and the terminal SHALL say so. When it looked up no network reference at Shodan or Cloudflare, they SHALL say so. They SHALL call neither result clean or a pass. The words SHALL name the service of the lookup, because osv-scanner checks the lock files of a review with an offline database.

#### Scenario: A review that looked up neither
- **WHEN** a review looks up no dependency and no network reference, and the terminal output is the summary or the full one
- **THEN** `review.md` and the terminal say `No dependency was looked up at OSV.dev.` and `No network reference was looked up at Shodan or Cloudflare.`, and call neither result clean or a pass
