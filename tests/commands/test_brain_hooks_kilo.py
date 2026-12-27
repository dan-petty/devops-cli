"""The digest plugin in the real Kilo (#11861).

The plugin uses a hook that Kilo marks as experimental, so each release of Kilo can change it. The
suite runs the Kilo of the devtools image, and an update of the image that breaks the plugin fails
here. It asserts no version. Each digest is invented, the home folder is a new one, and the model
endpoint is on loopback. `make test-openspec` selects the suite. A host with no Kilo skips it, and in
CI that is a failure.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import subprocess
import threading
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Final

import pytest
from typer.testing import CliRunner

from devops_cli.main import app
from devops_cli.roadmap.brain_pull import digest_folder

pytestmark = [
    pytest.mark.kilo_contract,
    pytest.mark.live("curl", "git", "kilo", "node"),
]

# Kilo calls no other host: it uses no cloud service, and the package that it installs for a plugin
# is there. A call of another kind meets a proxy that does not answer.
QUIET: Final = {
    **{f"KILO_DISABLE_{name}": "1" for name in ("AUTOUPDATE", "LSP_DOWNLOAD", "MODELS_FETCH")},
    **{"KILO_DISABLE_SESSION_INGEST": "1", "KILO_TELEMETRY_LEVEL": "off"},
    **{"HTTP_PROXY": "http://127.0.0.1:9", "HTTPS_PROXY": "http://127.0.0.1:9"},
    "NO_PROXY": "127.0.0.1",
}
# `sha256sum` gives the plugin the right name of the folder `slow`, but after the plugin must have
# stopped its wait.
SLOW_SHA256SUM: Final = """\
#!/bin/sh
text=$(cat)
case $text in */slow/*) sleep 8 ;; esac
printf %s "$text" | {program}
"""
# Give the hook of a new plugin each list of arguments, and print the system prompts after it.
CALLS: Final = """
const { default: plugin } = await import(process.argv[1])
const said = async (directory, input, ...output) => {
  const hooks = await plugin.server({ directory })
  await hooks["experimental.chat.system.transform"](input, ...output)
  return output[0]?.system ?? null
}
const [full, ...folders] = process.argv.slice(2), session = { sessionID: "s" }
console.log(JSON.stringify({
  full: await said(full, session, { system: ["own"] }),
  folders: await Promise.all([...folders, "", undefined].map((at) => said(at, session, { system: ["own"] }))),
  calls: await Promise.all([
    said(full, undefined, { system: ["own"] }), said(full, {}, { system: ["own"] }),
    said(full, session), said(full, session, {}), said(full, session, { system: "own" }),
  ]),
}))
"""
# Read the digest in the session `a`, replace the file, and read it in `a` and in a new session `b`.
SESSIONS: Final = """
import { writeFileSync } from "node:fs"
const [url, directory, file] = process.argv.slice(1)
const { default: plugin } = await import(url)
const hooks = await plugin.server({ directory })
const said = async (sessionID) => {
  const output = { system: [] }
  await hooks["experimental.chat.system.transform"]({ sessionID }, output)
  return output.system
}
const before = await said("a")
writeFileSync(file, "LATER")
console.log(JSON.stringify([before, await said("a"), await said("b")]))
"""


@pytest.fixture(autouse=True)
def home(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """A home folder with the plugin and with the package that Kilo installs next to it."""
    for program in ("kilo", "node"):
        if shutil.which(program) is None:
            message = f"{program} of the devtools image is not on PATH."
            pytest.fail(message) if os.environ.get("CI") else pytest.skip(message)
    folder = tmp_path / "home"
    for name in ("CONFIG", "DATA", "STATE", "CACHE"):
        monkeypatch.setenv(f"XDG_{name}_HOME", str(folder / name.lower()))
    monkeypatch.setenv("HOME", str(folder))
    kilo = folder / "config" / "kilo"
    (kilo / "node_modules").mkdir(parents=True)
    packages = {"": {"dependencies": {"@kilocode/plugin": "*"}}}
    lock = {"lockfileVersion": 3, "packages": packages}
    (kilo / "package-lock.json").write_text(json.dumps(lock), encoding="utf-8")
    result = CliRunner().invoke(app, ["brain", "hooks", "install", "--harness", "kilo"])
    assert result.exit_code == 0, result.output
    return folder


def _repository(root: Path, digest: str | None) -> Path:
    """A repository at `root` with an origin and with `digest` as its digest file."""
    root.mkdir(parents=True)
    identity = ("-c", "user.name=CI", "-c", "user.email=ci@example.com")
    for command in (
        ("init", "-q"),
        ("remote", "add", "origin", f"https://github.com/acme/{root.name}.git"),
        (*identity, "commit", "-q", "--allow-empty", "-m", "init"),
    ):
        _git(root, *command)
    if digest is not None:
        folder = digest_folder(root)
        folder.mkdir(parents=True)
        (folder / "kilo.md").write_text(digest, encoding="utf-8")
    return root


def _git(root: Path, *arguments: str) -> None:
    subprocess.run(["git", *arguments], cwd=root, check=True, capture_output=True)


@contextmanager
def _model() -> Iterator[tuple[str, list[str]]]:
    """The URL of a model that answers `done`, and the messages of each request as JSON."""
    requests: list[str] = []

    class Model(BaseHTTPRequestHandler):
        def log_message(self, *_: Any) -> None:
            """Print nothing."""

        def do_POST(self) -> None:
            body = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
            requests.append(json.dumps(body["messages"]))
            self.send_response(200)
            self.send_header("Content-Type", "text/event-stream")
            self.end_headers()
            base = {"id": "x", "object": "chat.completion.chunk", "created": 1, "model": "m"}
            for delta, reason in (({"role": "assistant", "content": "done"}, None), ({}, "stop")):
                choice = {"index": 0, "delta": delta, "finish_reason": reason}
                self.wfile.write(f"data: {json.dumps({**base, 'choices': [choice]})}\n\n".encode())
            self.wfile.write(b"data: [DONE]\n\n")

    server = ThreadingHTTPServer(("127.0.0.1", 0), Model)
    thread = threading.Thread(target=server.serve_forever)
    thread.start()
    try:
        yield f"http://127.0.0.1:{server.server_port}/v1", requests
    finally:
        server.shutdown()
        server.server_close()
        thread.join()


@contextmanager
def _kilo(env: Mapping[str, str], cwd: Path) -> Iterator[str]:
    """The URL of one Kilo server, as an editor starts it for all its folders."""
    argv = ["kilo", "serve", "--hostname", "127.0.0.1", "--port", "0"]
    with subprocess.Popen(argv, env=env, cwd=cwd, stdout=subprocess.PIPE, text=True) as server:
        assert server.stdout is not None
        try:
            found = (re.search(r"http://127\.0\.0\.1:\d+", line) for line in server.stdout)
            yield next(match.group() for match in found if match)
        finally:
            server.terminate()


def _post(url: str, folder: Path, body: dict[str, Any]) -> Any:
    """The answer of the Kilo server to a request of a client that works in `folder`."""
    header, data = f"x-kilo-directory: {folder}", json.dumps(body)
    argv = ["curl", "-sS", "--fail", "--json", data, "-H", header, url]
    return json.loads(subprocess.run(argv, check=True, capture_output=True, text=True).stdout)


def test_a_session_has_the_digest_of_its_own_repository_only(tmp_path: Path, home: Path) -> None:
    """One server has a session in each folder. A read of the digest that hangs stops no answer."""
    alpha, bravo, slow, bare = (
        _repository(tmp_path / name, f"ZEBRA of {name}")
        for name in ("alpha", "bravo", "slow", "bare")
    )
    _git(alpha, "worktree", "add", "-q", str(tmp_path / "tree"))
    _git(bare, "remote", "remove", "origin")
    program = shutil.which("sha256sum")
    (tmp_path / "bin").mkdir()
    (tmp_path / "bin" / "sha256sum").write_text(SLOW_SHA256SUM.format(program=program))
    (tmp_path / "bin" / "sha256sum").chmod(0o755)
    folders = (alpha, tmp_path / "tree", bravo, slow, bare)
    answers = {}

    with _model() as (model, requests):
        options = {"baseURL": model, "apiKey": "none"}
        local = {"npm": "@ai-sdk/openai-compatible", "options": options, "models": {"m": {}}}
        settings = {"model": "local/m", "provider": {"local": local}}
        (home / "config" / "kilo" / "kilo.json").write_text(json.dumps(settings))
        path = f"{tmp_path / 'bin'}:{os.environ['PATH']}"
        with _kilo({**os.environ, **QUIET, "PATH": path}, tmp_path) as url:
            for folder in folders:
                session = _post(f"{url}/session", folder, {})["id"]
                prompt = {"parts": [{"type": "text", "text": f"I am in {folder.name}."}]}
                answer = _post(f"{url}/session/{session}/message", folder, prompt)
                answers[folder.name] = [part.get("text") for part in answer["parts"]]

    digests = {
        folder.name: {
            tuple(re.findall(r"ZEBRA of \w+", text))
            for text in requests
            if f"I am in {folder.name}." in text
        }
        for folder in folders
    }
    assert ["done" in texts for texts in answers.values()] == [True] * 5
    assert digests == {
        "alpha": {("ZEBRA of alpha",)},
        "tree": {("ZEBRA of alpha",)},
        "bravo": {("ZEBRA of bravo",)},
        "slow": {()},
        "bare": {()},
    }


def test_a_call_that_the_plugin_does_not_know_adds_nothing_and_raises_nothing(
    tmp_path: Path, home: Path
) -> None:
    """Kilo ends the answer when the hook raises an error."""
    full, none, empty = (
        _repository(tmp_path / name, digest)
        for name, digest in (("full", "ZEBRA"), ("none", None), ("empty", ""))
    )
    plugin = home / "config" / "kilo" / "plugins" / "devops-brain-digest.js"
    folders = [str(folder) for folder in (full, none, empty, tmp_path, tmp_path / "missing")]
    argv = ["node", "--input-type=module", "-e", CALLS, plugin.as_uri(), *folders]

    ran = subprocess.run(argv, cwd=full, capture_output=True, text=True, check=False)

    assert (ran.returncode, ran.stderr) == (0, "")
    assert json.loads(ran.stdout) == {
        "full": ["own", "ZEBRA"],
        "folders": [["own"]] * 6,
        "calls": [["own"], ["own"], None, None, "own"],
    }


def test_a_session_keeps_the_text_of_its_first_read(tmp_path: Path, home: Path) -> None:
    """A later pull is for the next session of the same server. A system prompt that changes makes
    the provider read the whole session again."""
    root = _repository(tmp_path / "alpha", "FIRST")
    plugin = home / "config" / "kilo" / "plugins" / "devops-brain-digest.js"
    file = digest_folder(root) / "kilo.md"
    argv = ["node", "--input-type=module", "-e", SESSIONS, plugin.as_uri(), str(root), str(file)]

    ran = subprocess.run(argv, capture_output=True, text=True, check=False)

    assert (ran.returncode, ran.stderr) == (0, "")
    assert json.loads(ran.stdout) == [["FIRST"], ["FIRST"], ["LATER"]]
