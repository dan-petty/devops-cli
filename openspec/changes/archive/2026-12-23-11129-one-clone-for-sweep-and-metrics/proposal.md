# Proposal: #11129

## Why
The metrics job reads a clone folder that no code makes. The release metrics have no data, and the job still ends with success. The cleanup of an absent repository names the same wrong folder, so it deletes no clone.

## What Changes
- `repo_clone_path` in `src/devops_cli/roadmap/run.py` gives the one clone folder to `ensure_checkout`, the metrics job and the cleanup of an absent repository. The change deletes `sweep_clone_path`.
- The metrics job runs no `git fetch` in that clone, because a sweep can fetch in it at the same time.
- The metrics of a repository with no clone fail, and the error names the folder and the repository.
- `cleanup_absent_repositories` changes nothing when `service.repos` names no repository, because its path now names a real clone.
- The process seam names a missing working directory, and not the program, when a child cannot start in it.
- The change removes the requirement, the message and the constant of the retired lane clones. No code uses them, and the rule names the folder of the shared clone.

The change fits one pull request. #11128 changes the same files, so the two issues share it.

## Capabilities
- Modified: `roadmap-sweep`, `process-seam`, `roadmap-service-deployment`, `roadmap-service-lanes`.

## Impact
The path of a clone has the owner and the name in lower case. The metrics of a repository that no sweep has cloned now fail. No manifest, time limit or setting changes.

## Feasibility
- `sweep_clone_path` gave `roadmap/repos/<owner>/<name>/clone`. `ensure_checkout` writes `roadmap/<owner>/<name>/clone`. `git grep -n sweep_clone_path` showed no code that makes the first folder.
- Both WorkflowTemplates mount the claim `roadmap-service-home` at the folder of `DEVOPS_CLI_DATA_DIR`, so the metrics pod sees the clone of the sweep.
- `subprocess` raises `FileNotFoundError` for a missing program and for a missing `cwd`. The seam gave the first message for both.

## Existing Tool Considered
The change uses `ensure_checkout`, which exists, and adds no dependency. It deletes `sweep_clone_path` and the constant `CONST_ROADMAP_RUN_RETIRED_CLONE_DIRNAMES`, which no code used.
