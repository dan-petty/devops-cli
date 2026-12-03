## ADDED Requirements

### Requirement: The inbox lists each image digest that Argo CD has not rolled
`devops roadmap inbox` SHALL read the Argo CD Application `devops` with the credentials of the caller. It SHALL list, in the class `digest` after the class `queue`, one line for each image that the Application pins as `<image>:<tag>@<digest>` and whose tag names another digest now. The line SHALL name the image, the pinned digest and the digest of the tag, and its step SHALL be `devops argo cd applications get devops`. A registry that gives no digest SHALL give a line with its cause.

#### Scenario: A tag names another digest
- **WHEN** the Application pins an image to a digest, and the registry gives another digest for its tag
- **THEN** the inbox lists a line of the class `digest` with the image, both digests and `devops argo cd applications get devops`

#### Scenario: A pin in step
- **WHEN** the digest that the registry gives for the tag equals the pinned digest
- **THEN** the inbox lists no line of the class `digest`

### Requirement: The inbox says that the digest read needs the cluster
When the read of the Argo CD Application fails, the inbox SHALL list one line of the class `digest` that says that the read needs the cluster, with the cause, and SHALL still render the other lines. The Service SHALL gain no Kubernetes token and no other cluster credential for this line: the Service sends the gauge of the counted kinds only and makes no cluster read.

#### Scenario: No cluster connection
- **WHEN** `argocd.url` is not set, or the request to Argo CD fails
- **THEN** the inbox lists one line of the class `digest` that says that the read needs the cluster, and the lines of the other classes are the same as without it

### Requirement: The digest lines come once for each run
The digest is the state of the cluster and not of a repository, so a run SHALL list the digest lines once, under the first repository of the run, and `--dry-run` SHALL list the reads of the digest class once.

#### Scenario: Two repositories
- **WHEN** `service.repos` holds two repositories and the inbox runs with no `--repo`
- **THEN** the digest lines come under the first repository, and the second repository has none
