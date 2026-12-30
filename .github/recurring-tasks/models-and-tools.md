### Problem description

New models and new versions of open tools come out each month. One of them can make a job of the roadmap Service better or cheaper, or can replace code of this repository. This task looks for them. It comes back each month.

### Question

Which models and which maintained open tools of the month that ends on the date in the title are worth a trial in a job of the Service?

### How to work

- Read `docs/roadmap/jobs.md` for the jobs and `k8s/devops/configmap.yaml` for the model of each job.
- Read the release notes and the prices at the source: the page of the vendor or of the gateway for a model, and the repository for a tool. A search result or a list of another site is no proof.
- For a model, use a benchmark that names the exact version, the harness and the cost. Say when the source is the vendor.
- For a tool, read the license, the date of the last release, the date of the last commit and the open issues about Python 3.15. A tool with no release in the last 6 months is not maintained.
- Run no model. Propose no trial with a model that `SECURITY.md` puts on hold.
- Search the issues with the state `closed` for the name of each candidate. Do not propose a trial that an earlier item already answered, unless a new version changes the answer.

### Acceptance criteria

- A table has one row for each candidate: name and version, date of the release, job or code that it can improve, evidence, cost, license and the source URL of each statement.
- The finding names at most two trials. Each one has the job, the number of runs, the measure that decides it and its cost. Or the finding says that no candidate is worth a trial.
- The finding says which sources did not answer.
- The task proposes no new issue.
