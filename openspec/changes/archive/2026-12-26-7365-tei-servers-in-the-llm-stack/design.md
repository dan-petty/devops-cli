# Design: #7365

- **The reranker is a post-Helm path.** The deploy asks the cluster for the kinds of a post-Helm file before it applies the file. When the cluster does not serve `PodMonitor`, the deploy skips the whole file and prints a warning. The two alternatives are worse: a line in the first table fails on a cluster with no monitoring stack, and a second file for the `PodMonitor` changes the environment repository for this command alone.
- **The change adds no test.** A test of the paths would be a list of names of real files, so the dry run is the check. One existing test states the order of the post-Helm files, and it now names the reranker.
