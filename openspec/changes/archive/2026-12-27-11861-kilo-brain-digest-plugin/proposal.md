# Proposal: #11861

## Why

`devops brain memory pull` (#9697) keeps the digest of the project brain for Claude Code and Antigravity, and a session hook prints it. A session of Kilo gets nothing. The project files of Kilo have no hook for the start of a session, and an `instructions` entry in the user config of Kilo has no key of a repository: a session in a public repository would read the private digest of another one.

## What Changes

- `devops brain memory pull` also writes `kilo.md` to the digest folder of the repository.
- New command `devops brain hooks install --harness kilo`. It writes one plugin file to `kilo/plugins/` in the config folder of the user, and `--uninstall` removes it. It changes no config file of Kilo, and it leaves a file that it did not write.
- The plugin adds the text to the system prompt of each request of a session and of its subagents. It runs the shell command of the Claude Code hook for the folder of the session, so it finds the same folder by the same rule, and it reads at most 8,000 bytes in at most 3 seconds.
- The hooks of Claude Code, Antigravity and Kilo drop the variables by which the environment names a repository to git, such as `GIT_DIR`. Until this change merges, the two hooks of #9697 give a session the digest of the repository that `GIT_DIR` names.
- `make test-openspec` also runs the plugin in the Kilo of the devtools image, against a model endpoint on loopback. CI runs this target in the job `OpenSpec`.

## Capabilities

### New Capabilities

None.

### Modified Capabilities

- `project-brain/memory`: the file of Kilo, the plugin, its installation and its contract test, and the environment of the three hooks.

## Impact

A pull makes four calls to the endpoint in place of three. A user of Kilo runs the install command one time in each home folder, and again after an update of devops-cli. Kilo then installs its package `@kilocode/plugin` with about 32 packages (about 70 MB) from npm in its config folder. The plugin does not need them, nobody pins their versions, and Kilo runs no install script. The provider of the model that the user chooses in Kilo gets the digest, as it gets the code. The step of CI takes about 20 seconds more. The change fits one pull request.

The issue asked for a check that fails for each version of Kilo that nobody proved. The devtools image gets a new version several times on some days, and a test asserts no version (docs/TESTING.md). So the contract test repeats the proof with the version of the image, and an update fails only when the plugin does not work with it.

## Feasibility

- The hook `experimental.chat.system.transform` is in the plugin interface of Kilo 7.8.40 (the devtools image) and 7.11.3 (the newest release, also in the VS Code extension), with the same type. https://kilo.ai/docs/automate/extending/plugins calls it experimental and names no hook for the start of a session.
- Both versions ran in a temporary home folder with invented texts. Sessions ran in two repositories, a worktree, a repository with no origin and a folder with no repository, and the ones of the two repositories also side by side in one `kilo serve`. Each session, its subagent and its title request got the text of its own repository or nothing.
- A plugin whose hook raises an error ends the answer of the session, and one that waits blocks it. An error at the start of a plugin does not stop Kilo.
- Kilo installs `@kilocode/plugin` for a file in `plugins/`. With no network, the first session in each folder waits 1 to 2 minutes and then runs with the digest. For a file at another path that the setting `plugin` of `kilo.jsonc` names, both versions install nothing.
- With `GIT_DIR` of one repository in the environment of the server, the command of #9697 gave sessions in three other folders the text of that repository, because git prefers the variable to `-C`.

## Existing Tool Considered

The plugin interface of Kilo loads the file and calls the hook, and `git`, `sha256sum` and `head` find and read the text, as in the other two hooks. No plugin that gives one session the text of one repository is known: https://kilo.ai/docs/automate/extending/plugins lists none, and the `instructions` setting of Kilo has the fault above. The build costs about 0.5 M tokens and 0.5 agent-day. It deletes no internal code.
