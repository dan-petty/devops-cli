"""The chunks of a fixed sample belong to one version of the chunker. An index run skips a file
that an equal or later version chunked, so a change of the chunks with no new version never
reaches a file whose content stays the same (#11649)."""

from __future__ import annotations

import hashlib
import json
import mimetypes
from pathlib import Path

import pytest

from devops_cli.ai.ast.engine import LANG_ALIASES, LANG_TO_GRAMMAR
from devops_cli.ai.rag.chunker import SemanticChunker
from devops_cli.ai.rag.models import CodeChunk
from devops_cli.config.defaults import DEFAULT_RAG_CHUNK_OVERLAP, DEFAULT_RAG_CHUNK_SIZE

_PYTHON = '''"""Module text."""

import os

LIMIT = 3


@property
def first(value: int) -> int:
    """The first."""
    return value + LIMIT


SETTINGS = {"a": 1}
os.environ.get("HOME")


class Holder:
    """Holds values."""

    async def read(self) -> int:
        return 1

    def write(self) -> None:
        self.value = 2


if __name__ == "__main__":
    first(1)
'''

_MANIFEST = """apiVersion: v1
kind: ConfigMap
metadata:
  name: app-settings
data:
  key: value
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: app
"""

_MARKDOWN = """Text before the first heading.

# Guide

Intro.

## Install

```bash
# not a heading
make install
```

### Options

- one

## Use

Run it.
"""

_SHELL = """#!/usr/bin/env bash
# Four lines
# of a
# preamble.
set -eu

check() {
  kubectl get pods -n example
}

check
kubectl apply -f app.yaml
"""

_JAVASCRIPT = """import { readFile } from "node:fs";

const limit = 3;

export function outer() {
  function inner() { return limit; }
  return inner();
}

class Box {
  open() { return 1; }
}

outer();
"""

# One sample for each path of the chunker, with the language that the chunker gives its chunks.
# The sample of a grammar has a symbol and a line outside it.
_SAMPLES: dict[str, tuple[str, str]] = {
    "app.py": ("python", _PYTHON),
    "broken.py": ("python", "def broken(:\n    return 1\n\n\nvalue = 2\n"),
    "long.py": (
        "python",
        "def long():\n" + "".join(f"    v{n} = '{'word ' * 90}'\n" for n in range(120)),
    ),
    "k8s/app.yaml": ("yaml", _MANIFEST),
    "comment.yaml": ("yaml", "# Only a comment.\n"),
    "broken.yaml": ("yaml", "key: [1, 2\nother: value\n"),
    "guide.md": ("markdown", _MARKDOWN),
    "SKILL.md": ("markdown", "---\nname: app\n---\n\n# App\n\nUse the app.\n"),
    "long.md": (
        "markdown",
        "# Guide\n\n## Long\n\n" + "".join(f"Line {n} {'word ' * 90}\n" for n in range(120)),
    ),
    "note.md": ("markdown", "Text with no heading.\n\nA second paragraph.\n"),
    "manual.rst": ("rst", "Manual\n======\n\nText of the manual.\n"),
    "notes.txt": ("text", "A plain line.\n\nA second line.\n"),
    "words.txt": (
        "text",
        "".join(f"Line {n} of the text.\n" + "\n" * (n % 50 == 0) for n in range(900)),
    ),
    "one-line.txt": ("text", "word " * 9000 + "\n"),
    "settings.json": ("json", '{\n  "limit": 3\n}\n'),
    "query.sql": ("sql", "SELECT name\nFROM hosts\nWHERE id = 1;\n"),
    "check.sh": ("shell", _SHELL),
    "apply.sh": ("shell", "kubectl apply -f app.yaml\n"),
    "app.js": ("javascript", _JAVASCRIPT),
    "app.ts": (
        "typescript",
        "const limit = 3;\n\nexport interface Box {\n  size: number;\n}\n\n"
        "export function read(box: Box): number {\n  return box.size + limit;\n}\n",
    ),
    "view.tsx": (
        "typescript",
        "const title = 'App';\n\nexport function View() {\n  return <h1>{title}</h1>;\n}\n",
    ),
    "main.go": (
        "go",
        'package main\n\nimport "fmt"\n\ntype Box struct {\n\tSize int\n}\n\n'
        "func (b *Box) Read() int {\n\treturn b.Size\n}\n\nfunc main() {\n\tfmt.Println(1)\n}\n",
    ),
    "main.rs": (
        "rust",
        'use std::fs;\n\nstruct Holder {\n    size: u8,\n}\n\nfn main() {\n    fs::read("a");\n}\n',
    ),
    "App.java": (
        "java",
        "package app;\n\nimport java.util.List;\n\nclass App {\n  int read() { return 1; }\n}\n",
    ),
    "main.tf": (
        "hcl",
        'terraform {\n  required_version = ">= 1.9"\n}\n\nresource "null_resource" "app" {\n}\n',
    ),
    "App.cs": (
        "csharp",
        "using System;\n\nclass App\n{\n    int Read() { return 1; }\n}\n",
    ),
    "main.c": (
        "c",
        "#include <stdio.h>\n\nstatic int limit = 3;\n\nint main(void) {\n  return limit;\n}\n",
    ),
    "main.cpp": (
        "cpp",
        "#include <vector>\n\nnamespace app {\nclass Box {\n  int size;\n};\n}\n\nint main() { return 0; }\n",
    ),
    "Dockerfile": (
        "dockerfile",
        "ARG BASE=scratch\nFROM ${BASE} AS app\nCOPY app /app\nUSER 1000\n",
    ),
    "chart/templates/_helpers.tpl": (
        "helm",
        '{{/* Names. */}}\n{{- define "app.name" -}}\napp\n{{- end -}}\n',
    ),
}


def _write_samples(root: Path) -> None:
    for name, (_, text) in _SAMPLES.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(text, encoding="utf-8")
    (root / "chart" / "Chart.yaml").write_text("name: app\n", encoding="utf-8")


def _chunks(root: Path) -> dict[str, list[CodeChunk]]:
    chunker = SemanticChunker(
        chunk_size=DEFAULT_RAG_CHUNK_SIZE, chunk_overlap=DEFAULT_RAG_CHUNK_OVERLAP
    )
    return {
        name: chunker.chunk_file(root / name, relative_to=root, project_name="example/app")
        for name in _SAMPLES
    }


@pytest.fixture
def chunks(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> dict[str, list[CodeChunk]]:
    # The table of the standard library only: the files of the host, such as /etc/mime.types, can
    # give a sample another language.
    monkeypatch.setattr(mimetypes, "_db", mimetypes.MimeTypes())
    _write_samples(tmp_path)
    return _chunks(tmp_path)


def _digest(chunks: list[CodeChunk]) -> str:
    # A new field of the model that no chunk sets changes no chunk.
    dumped = [chunk.model_dump(exclude_defaults=True) for chunk in chunks]
    return hashlib.sha256(json.dumps(dumped, sort_keys=True).encode()).hexdigest()[:16]


# The version of the chunker, and the digest of the chunks that it makes of each sample.
_RECORDED_VERSION = 3
_RECORDED = {
    "app.py": "211641d30d1185dc",
    "broken.py": "4f7f81cf855666f8",
    "long.py": "5b92097b44ad76f7",
    "k8s/app.yaml": "60e07bf5f506ab51",
    "comment.yaml": "b47f80601c0473b1",
    "broken.yaml": "c382eac6de146854",
    "guide.md": "6f56fc361064ffe7",
    "SKILL.md": "c7afe4ce6e0ae2c9",
    "long.md": "8494a7f838dc2903",
    "note.md": "1a5bc40e1a173c9b",
    "manual.rst": "eb734b5c5b6f3e83",
    "notes.txt": "16166e8e07825513",
    "words.txt": "71b57250ef69f7a3",
    "one-line.txt": "ece3b1ea20df6f1f",
    "settings.json": "de88fb4ef3ee7ed9",
    "query.sql": "a0d741bf64a200f6",
    "check.sh": "8b2f24f223640241",
    "apply.sh": "ec9c8861d7524252",
    "app.js": "0afab4924ca4b6fb",
    "app.ts": "40bc296a0890e35e",
    "view.tsx": "db0a05f6cb3e1ecc",
    "main.go": "aca6df2e2e503dde",
    "main.rs": "4d49c4b5baf97540",
    "App.java": "5e423ba3bb1ea86b",
    "main.tf": "a75720c97e3b42af",
    "App.cs": "385c66839f891a3a",
    "main.c": "271e4b6b6b330e27",
    "main.cpp": "a452154b80f3d4a9",
    "Dockerfile": "48dc5666b2c3891b",
    "chart/templates/_helpers.tpl": "cc202645914fca17",
}


def test_each_parser_of_the_chunker_has_a_sample(chunks: dict[str, list[CodeChunk]]) -> None:
    languages = {name: {chunk.language for chunk in made} for name, made in chunks.items()}
    sampled = {LANG_ALIASES.get(language, language) for language, _ in _SAMPLES.values()}

    assert languages == {name: {language} for name, (language, _) in _SAMPLES.items()}
    # The chunker reads a .tsx file as TypeScript. The engine parses a Helm template itself.
    assert {*LANG_TO_GRAMMAR, "helm"} - {"tsx"} <= sampled


def test_a_change_of_the_chunks_has_a_new_chunker_version(
    chunks: dict[str, list[CodeChunk]],
) -> None:
    made = {name: _digest(sample) for name, sample in chunks.items()}
    changed = sorted(name for name in made if made[name] != _RECORDED.get(name))

    assert (SemanticChunker.version, changed) == (_RECORDED_VERSION, []), (
        "The chunks of a sample changed. Add 1 to SemanticChunker.version, so that each index run "
        "embeds the unchanged files again, and record that version with these digests: "
        f"{json.dumps(made, indent=4)}"
    )
