"""One clone that `devops repos remotes` and `devops repos sync` work on, scripted through
`git_fake` (#1090).

`ScriptedClone` answers each git command that `ensure_clone_remotes` and `sync_repo_to_gitea` start
in the clone from the state of that clone: the URL of the `gitea` remote, the values of each config key, the branches of
`origin` and the branches that Gitea holds. A command that changes the state, such as
`git config --add`, changes it, so a test can run the command twice on one clone and read the
state after each run. The config answers follow git: `--replace-all` sets the whole value list of
a key, `--add` appends, and `--unset-all` exits with 5 when the key is not set.

A git command that the class does not know fails the test and names the command.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pytest

from tests.support.fakes.git import GitFake
from tests.support.fakes.process import ProcessAnswer, ProcessCall

GITEA_URL = "https://git.example.com"
HELPER_KEY = f"credential.{GITEA_URL}.helper"
HELPER_PAIR = ["", "!devops repos gitea credential"]
SHA_A = "a" * 40
SHA_B = "b" * 40


@dataclass
class ScriptedClone:
    """The state of one clone and the git answers that follow from it."""

    git_fake: GitFake
    path: Path
    origin_url: str | None = "https://github.com/myorg/myrepo.git"
    default_branch: str = "main"
    origin_branches: dict[str, str] = field(default_factory=lambda: {"main": SHA_A})
    # The URL of the `gitea` remote, or None while the clone has no such remote.
    gitea_remote: str | None = None
    # The branches that Gitea holds, with their commits.
    gitea_heads: dict[str, str] = field(default_factory=dict)
    # The value list of each config key that the command wrote.
    config: dict[str, list[str]] = field(default_factory=dict)
    # The answer of the next pushes, or None for a push that works.
    push_failure: ProcessAnswer | None = None
    # A config key that git refuses to change: each `git config` call on it exits with 1 and
    # leaves the value as it is.
    failing_config_key: str | None = None
    failing_config_stderr: str = (
        "error: could not lock config file .git/config: Permission denied\n"
    )
    ls_remote_returncode: int = 0
    # Each git push, as the refspecs it names.
    pushes: list[tuple[str, ...]] = field(default_factory=list)
    # Each key that `git config --unset-all` named.
    unset_keys: list[str] = field(default_factory=list)

    def install(self) -> ScriptedClone:
        """Make `git_fake` answer the commands of this clone from its state."""
        prefix = ("git", "-C", str(self.path))
        self.git_fake.answer(lambda call: call.argv[:3] == prefix, self._answer)
        return self

    def _answer(self, call: ProcessCall) -> ProcessAnswer:
        words = call.argv[3:]
        handler = {
            "symbolic-ref": self._symbolic_ref,
            "remote": self._remote,
            "config": self._config,
            "for-each-ref": self._for_each_ref,
            "rev-parse": self._rev_parse,
            "ls-remote": self._ls_remote,
            "push": self._push,
        }.get(words[0] if words else "")
        if handler is None:
            pytest.fail(
                f"unscripted git command in the clone: {' '.join(call.argv)}", pytrace=False
            )
        return handler(words[1:])

    def _symbolic_ref(self, _args: tuple[str, ...]) -> ProcessAnswer:
        if self.origin_url is None:
            return ProcessAnswer(
                returncode=128, stderr="fatal: ref refs/remotes/origin/HEAD is not a symbolic ref\n"
            )
        return ProcessAnswer(stdout=f"origin/{self.default_branch}\n")

    def _remote(self, args: tuple[str, ...]) -> ProcessAnswer:
        if args == ():
            names = []
            if self.origin_url:
                names.append("origin")
            if self.gitea_remote:
                names.append("gitea")
            return ProcessAnswer(stdout="\n".join(names) + ("\n" if names else ""))
        if args == ("-v",):
            lines = []
            if self.origin_url:
                lines.append(f"origin {self.origin_url} (fetch)")
            if self.gitea_remote:
                lines.append(f"gitea {self.gitea_remote} (fetch)")
            return ProcessAnswer(stdout="\n".join(lines) + ("\n" if lines else ""))
        if args == ("get-url", "gitea"):
            return ProcessAnswer(stdout=f"{self.gitea_remote}\n")
        if args[:2] in (("add", "gitea"), ("set-url", "gitea")):
            self.gitea_remote = args[2]
            return ProcessAnswer()
        pytest.fail(f"unscripted git remote command: {' '.join(args)}", pytrace=False)

    def _config(self, args: tuple[str, ...]) -> ProcessAnswer:
        mode = args[0]
        key = args[1] if mode.startswith("--") else args[0]
        if mode == "--unset-all":
            self.unset_keys.append(key)
        if key == self.failing_config_key:
            return ProcessAnswer(returncode=1, stderr=self.failing_config_stderr)
        if mode == "--replace-all":
            self.config[key] = [args[2]]
        elif mode == "--add":
            self.config.setdefault(key, []).append(args[2])
        elif mode == "--unset-all":
            if key not in self.config:
                return ProcessAnswer(returncode=5)
            del self.config[key]
        else:
            self.config[key] = [args[1]]
        return ProcessAnswer()

    def _for_each_ref(self, _args: tuple[str, ...]) -> ProcessAnswer:
        return ProcessAnswer(stdout="\n".join(["HEAD", *self.origin_branches]) + "\n")

    def _rev_parse(self, args: tuple[str, ...]) -> ProcessAnswer:
        shas = [self.origin_branches[ref.removeprefix("refs/remotes/origin/")] for ref in args]
        return ProcessAnswer(stdout="\n".join(shas) + "\n")

    def _ls_remote(self, _args: tuple[str, ...]) -> ProcessAnswer:
        if self.ls_remote_returncode:
            return ProcessAnswer(returncode=self.ls_remote_returncode, stderr="fatal: no route\n")
        lines = [f"{sha}\trefs/heads/{name}" for name, sha in self.gitea_heads.items()]
        return ProcessAnswer(stdout="\n".join(lines) + ("\n" if lines else ""))

    def _push(self, args: tuple[str, ...]) -> ProcessAnswer:
        porcelain = "--porcelain" in args
        refspecs = tuple(arg for arg in args if arg != "--porcelain")[1:]
        self.pushes.append(refspecs)
        if self.push_failure is not None:
            return self.push_failure
        for spec in refspecs:
            name = spec.split(":", 1)[0].removeprefix("refs/remotes/origin/")
            self.gitea_heads[name] = self.origin_branches[name]
        if porcelain:
            lines = [f"*\t{spec}\t[new branch]" for spec in refspecs]
            return ProcessAnswer(stdout=f"To {GITEA_URL}\n" + "\n".join(lines) + "\nDone\n")
        return ProcessAnswer(stderr=f"To {GITEA_URL}\n * [new branch] main -> main\n")
