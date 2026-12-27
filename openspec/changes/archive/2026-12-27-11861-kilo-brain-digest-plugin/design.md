# Design

## Context

Kilo 7 calls the hooks of a plugin with the folder of a session. `experimental.chat.system.transform` can add text to the system prompt. Kilo calls it for each model request, and waits for it. One Kilo server, such as the one of the VS Code extension, has sessions of many repositories.

## Decisions

### D1. The plugin belongs to the user

A plugin in a repository would need one copy in each repository, and Kilo would install its 70 MB package in each checkout. The digest exists only on a workstation that has a brain URL. So the user installs one file, and a repository does not name it. No start of a server and no container start writes it, because a file that runs code in each session of the user needs a command of the user.

### D2. The plugin runs the command of the Claude Code hook

The rule for the folder is the hash of the git common folder and the origin. The plugin gives this command to `sh`, with the folder of the session as its argument and `kilo.md` as the file. So the rule is not written a second time in JavaScript, and the tests of the two other hooks run this command too: another repository, another origin, no origin, another checkout at the same path, a worktree and a large file.

Kilo makes one instance of a plugin for each folder, and gives it that folder at its start. A session keeps its folder: a request that a client sends for another folder goes to the instance of the session.

### D3. A fault gives no text

An error of the hook ends the answer, and a hook that waits blocks it. So the hook catches each error, and the read ends after 3 seconds, the limit of the Claude Code hook. A call with no session, such as the one that writes a new agent, gets no text.

### D4. A session reads the file one time

A pull can replace the file while a session runs. A system prompt that changes makes the provider read the whole session again, because the cache of the prompt starts at its first word. The other harnesses read the digest at the start of a session too.

### D5. The first line says who wrote the file

The install command compares the first line. It replaces an older file of its own, and refuses a file of somebody else, also with `--uninstall`. It asks for `--harness`, because the scaffold gives the hooks of the other harnesses to a project, and a reader of the command must see which one it installs.

### D6. The contract test runs the real Kilo, and asserts no version

The hook is experimental, so only a run of the real program shows that it works. The test installs the plugin with the command and starts one `kilo serve` with sessions in a checkout, a worktree, a second repository, a repository whose read hangs and one with no origin. The model endpoint is a server of the test. The folder `node_modules` and a lock file that names the package are there before the start, so Kilo installs nothing, and a proxy that does not answer stops each other call. A second test calls the hook with other arguments in Node, because no session of Kilo does that.

The target `make test-openspec` holds the test. Its job runs in the devtools image, which has the pinned `kilo` and `node`, so no new target and no new step of CI is needed. On a host with no Kilo the test skips. With the variable `CI`, it fails.

### D7. The hooks take no repository from the environment

A git hook and some dotfiles tools export `GIT_DIR`, and git prefers it to `-C`. A harness that starts below such a program would give each session the text of one repository. So the command starts with `unset $(git rev-parse --local-env-vars)`, the list that git itself gives for a script that changes to another repository. The pull drops these variables too. It keeps `GIT_CONFIG_COUNT`, because the devcontainer sets the credential helper with it. The hooks need no such setting, and where it changes the origin they find no file.

The three hooks run one command text, so the repair is in all of them.

### D8. The file stays in `plugins/`

Kilo installs its package for a file in this folder. A file at another path needs an entry in `kilo.jsonc`, and then Kilo installs nothing. But the command does not edit a file of the user with comments and settings of its own. The document gives this form to a person who has no npm or no network.

## Rejected alternatives

- **An `instructions` entry in the user config of Kilo.** Each session of the user reads it.
- **A plugin in the scaffold of a project.** See D1.
- **The hash in JavaScript.** Two implementations of one rule can differ, and a difference can show a private text in the wrong session.
- **A check of the version of Kilo.** It stops each update of the image, also one that changes nothing for the plugin.
