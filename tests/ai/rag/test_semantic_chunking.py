"""Unit tests for semantic chunker (AST, YAML, Markdown, sliding window)."""

from __future__ import annotations

from pathlib import Path

import pytest

from devops_cli.ai.rag.chunker import MAX_CHUNK_FILE_SIZE_BYTES, SemanticChunker
from devops_cli.ai.rag.models import CodeChunk


def test_chunk_python_file(tmp_path: Path) -> None:
    code = '''"""Sample module."""

class MyService:
    def execute(self) -> None:
        pass

def top_level_func(a: int) -> int:
    return a + 1
'''
    py_file = tmp_path / "service.py"
    py_file.write_text(code, encoding="utf-8")

    chunker = SemanticChunker()
    chunks = chunker.chunk_file(py_file, relative_to=tmp_path)

    assert len(chunks) >= 2
    symbols = [sym for c in chunks for sym in c.symbol_names]
    assert "MyService" in symbols or "MyService.execute" in symbols
    assert "top_level_func" in symbols
    assert all(c.language == "python" for c in chunks)


def test_chunk_yaml_manifests(tmp_path: Path) -> None:
    manifest = """apiVersion: v1
kind: Service
metadata:
  name: my-svc
spec:
  ports:
    - port: 80
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: my-deploy
spec:
  replicas: 1
"""
    yaml_file = tmp_path / "k8s.yaml"
    yaml_file.write_text(manifest, encoding="utf-8")

    chunker = SemanticChunker()
    chunks = chunker.chunk_file(yaml_file, relative_to=tmp_path)

    assert len(chunks) == 2
    assert chunks[0].doc_type == "manifest"
    assert "Service" in chunks[0].symbol_names or "my-svc" in chunks[0].symbol_names
    assert "Deployment" in chunks[1].symbol_names or "my-deploy" in chunks[1].symbol_names


def test_chunk_markdown(tmp_path: Path) -> None:
    doc = """# Introduction
This is the intro section.

## Architecture
Architecture details here.

## Deployment
Deployment instructions.
"""
    md_file = tmp_path / "README.md"
    md_file.write_text(doc, encoding="utf-8")

    chunker = SemanticChunker()
    chunks = chunker.chunk_file(md_file, relative_to=tmp_path)

    assert len(chunks) >= 2
    assert all(c.doc_type == "doc" for c in chunks)
    titles = [s for c in chunks for s in c.symbol_names]
    assert any("Architecture" in t for t in titles)


def test_chunk_file_defensive_boundaries(tmp_path: Path) -> None:
    """Verify that chunk_file defensively returns empty list for symlinks, oversized files, and traversal attempts."""
    chunker = SemanticChunker()

    # 1. Path outside relative_to (containment check)
    outside_dir = tmp_path / "outside"
    outside_dir.mkdir()
    outside_file = outside_dir / "external.py"
    outside_file.write_text("x = 1\n", encoding="utf-8")
    inside_dir = tmp_path / "inside"
    inside_dir.mkdir()
    chunks_traversal = chunker.chunk_file(outside_file, relative_to=inside_dir)

    # 2. Symlink
    target_file = inside_dir / "real.py"
    target_file.write_text("y = 2\n", encoding="utf-8")
    symlink_file = inside_dir / "link.py"
    symlink_file.symlink_to(target_file)
    chunks_symlink = chunker.chunk_file(symlink_file, relative_to=inside_dir)

    # 3. Oversized file (a sparse file, so no byte of it is written or read)
    huge = inside_dir / "huge.py"
    with huge.open("wb") as handle:
        handle.truncate(MAX_CHUNK_FILE_SIZE_BYTES + 1)
    chunks_oversized = chunker.chunk_file(huge, relative_to=inside_dir)

    assert (chunks_traversal, chunks_symlink, chunks_oversized) == ([], [], [])


def test_chunk_synthetic_file_bounds_tokens(tmp_path: Path) -> None:
    """A 4,000-line synthetic file is chunked so that every chunk is <= 8,192 tokens."""
    from devops_cli.ai.context_budget import count_tokens
    from devops_cli.config.constants import CONST_RAG_MAX_CHUNK_TOKENS

    lines = [f"line_{i} = 'some payload text content that spans lines'\n" for i in range(4000)]
    synthetic_file = tmp_path / "synthetic_large.py"
    synthetic_file.write_text("".join(lines), encoding="utf-8")

    chunker = SemanticChunker()
    chunks = chunker.chunk_file(synthetic_file, relative_to=tmp_path)

    assert len(chunks) > 0
    assert all(count_tokens(c.content) <= CONST_RAG_MAX_CHUNK_TOKENS for c in chunks)


def test_chunk_dense_punctuation_stays_under_token_limit(tmp_path: Path) -> None:
    """A file with dense punctuation is split into chunks that all stay under the real token limit."""
    from devops_cli.ai.context_budget import count_tokens
    from devops_cli.config.constants import CONST_RAG_MAX_CHUNK_TOKENS

    dense_text = "!@#$%^&*()_+-=[]{}|;:,.<>?" * 550
    punct_file = tmp_path / "dense.txt"
    punct_file.write_text(dense_text, encoding="utf-8")

    chunker = SemanticChunker()
    chunks = chunker.chunk_file(punct_file, relative_to=tmp_path)

    assert len(chunks) >= 2
    assert all(count_tokens(c.content) <= CONST_RAG_MAX_CHUNK_TOKENS for c in chunks)


def test_chunk_markdown_fenced_code_blocks_ignore_comment_headings(tmp_path: Path) -> None:
    """Markdown sections are not split on # comment lines inside fenced code blocks."""
    doc = """# Introduction
Introductory section.

```bash
# comment inside code block
echo "hello world"
```

## Architecture
Architecture details.
"""
    md_file = tmp_path / "fenced.md"
    md_file.write_text(doc, encoding="utf-8")

    chunker = SemanticChunker()
    chunks = chunker.chunk_file(md_file, relative_to=tmp_path)

    assert len(chunks) == 2
    titles = [s for c in chunks for s in c.symbol_names]
    assert "Introduction" in titles
    assert "Architecture" in titles
    assert not any("comment inside code block" in t for t in titles)


def test_chunk_yaml_two_documents_nested_name(tmp_path: Path) -> None:
    """A two-document YAML file emits top-level kind and metadata.name only, ignoring nested name."""
    manifest = """apiVersion: v1
kind: Service
metadata:
  name: my-svc
spec:
  ports:
    - name: http
      port: 80
---
apiVersion: apps/v1
kind: Deployment
metadata:
  name: my-deploy
spec:
  template:
    metadata:
      name: nested-pod-name
    spec:
      containers:
        - image: busybox
"""
    yaml_file = tmp_path / "multi.yaml"
    yaml_file.write_text(manifest, encoding="utf-8")

    chunker = SemanticChunker()
    chunks = chunker.chunk_file(yaml_file, relative_to=tmp_path)

    assert len(chunks) == 2
    doc1_symbols = chunks[0].symbol_names
    doc2_symbols = chunks[1].symbol_names
    assert "nested-pod-name" not in doc2_symbols
    assert any("Service" in s or "my-svc" in s for s in doc1_symbols)
    assert any("Deployment" in s or "my-deploy" in s for s in doc2_symbols)


def test_chunk_python_300_constants_after_imports(tmp_path: Path) -> None:
    """Module-level constants following imports are all placed into chunks (#4967)."""
    from devops_cli.ai.rag.chunker import count_chunk_tokens
    from devops_cli.config.constants import CONST_RAG_MAX_CHUNK_TOKENS

    lines = [
        "from __future__ import annotations",
        "from typing import Final",
        "",
        *(f'CONST_{i:03d}: Final[str] = "payload_value_{i:03d}"' for i in range(300)),
        "",
    ]
    mod_file = tmp_path / "many_constants.py"
    mod_file.write_text("\n".join(lines), encoding="utf-8")

    chunks = SemanticChunker().chunk_file(mod_file, relative_to=tmp_path)
    all_text = "\n".join(c.content for c in chunks)

    assert len(chunks) >= 2
    assert all(count_chunk_tokens(c.content) <= CONST_RAG_MAX_CHUNK_TOKENS for c in chunks)
    missing = [f"CONST_{i:03d}" for i in range(300) if f"CONST_{i:03d}" not in all_text]
    assert missing == []


def test_pieces_of_one_long_line_have_distinct_ids(tmp_path: Path) -> None:
    line = "def f(): return 1" + " + 1" * 8000
    py_file = tmp_path / "long_line.py"
    py_file.write_text(line + "\n", encoding="utf-8")

    chunks = SemanticChunker().chunk_file(py_file, relative_to=tmp_path)

    ids = [chunk.id for chunk in chunks]
    assert len(chunks) > 1
    assert len(set(ids)) == len(ids)


def test_a_javascript_line_with_two_functions_gives_one_chunk(tmp_path: Path) -> None:
    js_file = tmp_path / "two.js"
    js_file.write_text("function a(){return 1}function b(){return 2}\n", encoding="utf-8")

    chunks = SemanticChunker().chunk_file(js_file, relative_to=tmp_path)

    on_line = [chunk for chunk in chunks if (chunk.start_line, chunk.end_line) == (1, 1)]
    assert len(on_line) == 1
    assert set(on_line[0].symbol_names) == {"a", "b"}


def test_a_javascript_function_on_each_of_two_lines_gives_one_chunk_each(
    tmp_path: Path,
) -> None:
    js_file = tmp_path / "two_lines.js"
    js_file.write_text("function a(){return 1}\nfunction b(){return 2}\n", encoding="utf-8")

    chunks = SemanticChunker().chunk_file(js_file, relative_to=tmp_path)

    assert [(c.start_line, c.end_line, c.symbol_names) for c in chunks] == [
        (1, 1, ["a"]),
        (2, 2, ["b"]),
    ]


def test_a_javascript_file_with_100_functions_on_one_line_has_unique_ids(
    tmp_path: Path,
) -> None:
    line = "".join(f"function f{i}(){{return {i}}}" for i in range(100))
    js_file = tmp_path / "many.js"
    js_file.write_text(line + "\n", encoding="utf-8")

    chunks = SemanticChunker().chunk_file(js_file, relative_to=tmp_path)

    ids = [chunk.id for chunk in chunks]
    assert len(set(ids)) == len(ids)
    texts = [(chunk.content, chunk.start_line, chunk.end_line) for chunk in chunks]
    assert len(set(texts)) == len(texts)


def test_a_nested_function_adds_its_name_to_the_chunk_of_its_outer_function(
    tmp_path: Path,
) -> None:
    js_file = tmp_path / "nested.js"
    js_file.write_text(
        "function outer(){\n  function inner(){\n    return 1\n  }\n  return 2\n}\n",
        encoding="utf-8",
    )

    chunks = SemanticChunker().chunk_file(js_file, relative_to=tmp_path)

    assert [(chunk.start_line, chunk.end_line) for chunk in chunks] == [(1, 6)]
    assert set(chunks[0].symbol_names) == {"outer", "inner"}


def test_a_nested_function_and_a_split_outer_chunk_have_no_duplicate_chunks(
    tmp_path: Path,
) -> None:
    terms = "".join(f" + {i}" for i in range(8000))
    source = (
        f"function outer(){{{terms}\n"
        "  function inner(){\n"
        "    return 1\n"
        "  }\n"
        f"  return 2{terms}\n"
        "}\n"
    )
    js_file = tmp_path / "nested_split.js"
    js_file.write_text(source, encoding="utf-8")

    chunks = SemanticChunker().chunk_file(js_file, relative_to=tmp_path)

    ids = [chunk.id for chunk in chunks]
    assert len(set(ids)) == len(ids)
    texts = [(chunk.content, chunk.start_line, chunk.end_line) for chunk in chunks]
    assert len(set(texts)) == len(texts)


def test_two_functions_that_meet_on_one_long_line_have_no_duplicate_chunks(
    tmp_path: Path,
) -> None:
    terms = "".join(f" + {i}" for i in range(8000))
    source = f"function a(){{\nreturn 1{terms}}}function b(){{return 2{terms}\n}}\n"
    js_file = tmp_path / "meet.js"
    js_file.write_text(source, encoding="utf-8")

    chunks = SemanticChunker().chunk_file(js_file, relative_to=tmp_path)

    ids = [chunk.id for chunk in chunks]
    assert len(set(ids)) == len(ids)
    texts = [(chunk.content, chunk.start_line, chunk.end_line) for chunk in chunks]
    assert len(set(texts)) == len(texts)
    assert all({"a", "b"} <= set(chunk.symbol_names) for chunk in chunks)


# Tokenizes all mutated source files in src/ (475 MB).
@pytest.mark.mutation_skip
def test_python_source_line_coverage_meets_thresholds() -> None:
    """Python chunking covers at least 0.98 of src/ lines overall and 0.95 of constants & defaults."""
    from tests.support.paths import REPO_ROOT

    chunker = SemanticChunker()
    total_non_empty = 0
    total_covered = 0
    target_ratios: dict[str, float] = {}

    for py_path in sorted((REPO_ROOT / "src").rglob("*.py")):
        lines = py_path.read_text(encoding="utf-8").splitlines()
        non_empty = {idx for idx, line in enumerate(lines, 1) if line.strip()}
        if not non_empty:
            continue
        chunks = chunker.chunk_file(py_path, relative_to=REPO_ROOT)
        covered = {n for chunk in chunks for n in range(chunk.start_line, chunk.end_line + 1)}
        hit = covered & non_empty
        total_non_empty += len(non_empty)
        total_covered += len(hit)
        rel = py_path.relative_to(REPO_ROOT).as_posix()
        if rel in ("src/devops_cli/config/constants.py", "src/devops_cli/config/defaults.py"):
            target_ratios[rel] = len(hit) / len(non_empty)

    assert total_covered / total_non_empty >= 0.98
    assert target_ratios["src/devops_cli/config/constants.py"] >= 0.95
    assert target_ratios["src/devops_cli/config/defaults.py"] >= 0.95


def _assert_each_non_empty_line_is_in_a_chunk(chunks: list[CodeChunk], source: str) -> None:
    """Assert that every non-empty line of `source` is in a chunk and that chunk ids are unique."""
    non_empty = {line_no for line_no, line in enumerate(source.splitlines(), 1) if line.strip()}
    covered = {
        line_no for chunk in chunks for line_no in range(chunk.start_line, chunk.end_line + 1)
    }
    assert non_empty - covered == set()
    ids = [chunk.id for chunk in chunks]
    assert len(set(ids)) == len(ids)


def test_a_shell_file_indexes_each_non_empty_line(tmp_path: Path) -> None:
    """A shell file keeps the lines outside its functions in a chunk (#11466)."""
    source = (
        "#!/bin/bash\n"
        "set -euo pipefail\n"
        "\n"
        "deploy() {\n"
        "  echo deploying\n"
        "}\n"
        "\n"
        "kubectl get pods -n example\n"
        "deploy\n"
    )
    script = tmp_path / "deploy.sh"
    script.write_text(source, encoding="utf-8")

    chunks = SemanticChunker().chunk_file(script, relative_to=tmp_path)

    _assert_each_non_empty_line_is_in_a_chunk(chunks, source)


def test_a_shell_top_level_line_is_in_a_chunk(tmp_path: Path) -> None:
    """A top-level `kubectl` line after a function is in a chunk (#11466)."""
    source = "#!/bin/bash\ncheck() { echo ok; }\nkubectl get pods -n example\ncheck\n"
    script = tmp_path / "a.sh"
    script.write_text(source, encoding="utf-8")

    chunks = SemanticChunker().chunk_file(script, relative_to=tmp_path)

    containing = [chunk for chunk in chunks if "kubectl get pods -n example" in chunk.content]
    assert len(containing) == 1
    _assert_each_non_empty_line_is_in_a_chunk(chunks, source)


def test_a_javascript_file_indexes_each_non_empty_line(tmp_path: Path) -> None:
    """A JavaScript file keeps the lines outside its functions and classes in a chunk (#11466)."""
    source = (
        "const GREETING = 'hello'\n"
        "\n"
        "function greet(name) {\n"
        "  return GREETING + name\n"
        "}\n"
        "\n"
        "console.log(greet('world'))\n"
    )
    script = tmp_path / "greet.mjs"
    script.write_text(source, encoding="utf-8")

    chunks = SemanticChunker().chunk_file(script, relative_to=tmp_path)

    _assert_each_non_empty_line_is_in_a_chunk(chunks, source)


def test_a_typescript_file_indexes_each_non_empty_line(tmp_path: Path) -> None:
    """A TypeScript file keeps the lines outside its classes and functions in a chunk (#11466)."""
    source = (
        "const NAME: string = 'example'\n"
        "\n"
        "export class Greeter {\n"
        "  greet(): string {\n"
        "    return NAME\n"
        "  }\n"
        "}\n"
        "\n"
        "console.log(new Greeter().greet())\n"
    )
    script = tmp_path / "greeter.ts"
    script.write_text(source, encoding="utf-8")

    chunks = SemanticChunker().chunk_file(script, relative_to=tmp_path)

    _assert_each_non_empty_line_is_in_a_chunk(chunks, source)


def test_an_opentofu_file_indexes_each_non_empty_line(tmp_path: Path) -> None:
    """An OpenTofu file keeps the lines outside its blocks in a chunk (#11466)."""
    source = (
        'resource "aws_s3_bucket" "data" {\n'
        '  bucket = "example-data"\n'
        "}\n"
        "\n"
        "terraform {\n"
        '  required_version = ">= 1.0"\n'
        "}\n"
        "\n"
        "# End of the module.\n"
    )
    script = tmp_path / "main.tf"
    script.write_text(source, encoding="utf-8")

    chunks = SemanticChunker().chunk_file(script, relative_to=tmp_path)

    _assert_each_non_empty_line_is_in_a_chunk(chunks, source)


def test_a_shell_preamble_keeps_each_line_in_one_chunk(tmp_path: Path) -> None:
    """A preamble line of a shell file is in one chunk only, and each chunk id is unique (#11466)."""
    source = (
        "#!/bin/bash\n"
        "# Deploy the example namespace.\n"
        "set -euo pipefail\n"
        "\n"
        "deploy() {\n"
        "  echo deploying\n"
        "}\n"
    )
    script = tmp_path / "preamble.sh"
    script.write_text(source, encoding="utf-8")

    chunks = SemanticChunker().chunk_file(script, relative_to=tmp_path)

    for line_no in (1, 2, 3):
        holding = [chunk for chunk in chunks if chunk.start_line <= line_no <= chunk.end_line]
        assert len(holding) == 1
    ids = [chunk.id for chunk in chunks]
    assert len(set(ids)) == len(ids)


def test_a_fully_covered_file_keeps_its_chunks(tmp_path: Path) -> None:
    """A JavaScript file whose non-empty lines are all in symbols keeps its chunks (#11466)."""
    source = "function a() {\n  return 1\n}\n\nfunction b() {\n  return 2\n}\n"
    script = tmp_path / "covered.js"
    script.write_text(source, encoding="utf-8")

    chunks = SemanticChunker().chunk_file(script, relative_to=tmp_path)

    assert [(chunk.start_line, chunk.end_line, chunk.content) for chunk in chunks] == [
        (1, 3, "function a() {\n  return 1\n}"),
        (5, 7, "function b() {\n  return 2\n}"),
    ]
    ids = [chunk.id for chunk in chunks]
    assert len(set(ids)) == len(ids)


def test_blank_and_closing_bracket_spans_make_no_chunk(tmp_path: Path) -> None:
    """An uncovered span of blank lines or closing brackets makes no chunk (#11466)."""
    source = "function a() {\n  return 1\n}\n\n}\nfunction b() {\n  return 2\n}\n\n});\n"
    script = tmp_path / "brackets.js"
    script.write_text(source, encoding="utf-8")

    chunks = SemanticChunker().chunk_file(script, relative_to=tmp_path)

    assert [(chunk.start_line, chunk.end_line) for chunk in chunks] == [(1, 3), (6, 8)]


def test_line_window_uses_token_unit_and_settings_describe_tokens(tmp_path: Path) -> None:
    """Line-window chunk_size/overlap use tokens (`count_chunk_tokens`), and settings document it."""
    from devops_cli.ai.rag.chunker import count_chunk_tokens
    from devops_cli.config.settings import AIRAGConfig

    desc = AIRAGConfig.model_fields["chunk_size"].description or ""
    overlap_desc = AIRAGConfig.model_fields["chunk_overlap"].description or ""
    assert "token" in desc.lower()
    assert "token" in overlap_desc.lower()

    text_file = tmp_path / "notes.txt"
    text_file.write_text(
        "\n".join(
            f"entry_{i:03d} alpha beta gamma delta epsilon zeta eta theta" for i in range(150)
        )
        + "\n",
        encoding="utf-8",
    )

    chunks = SemanticChunker(chunk_size=512, chunk_overlap=64).chunk_file(
        text_file, relative_to=tmp_path
    )

    assert len(chunks) >= 2
    assert all(count_chunk_tokens(c.content) <= 512 for c in chunks)
    assert chunks[1].start_line <= chunks[0].end_line


def test_line_window_clamps_to_max_chunk_tokens(tmp_path: Path) -> None:
    """Line-window clamps chunk_size above CONST_RAG_MAX_CHUNK_TOKENS cleanly with overlap (#4967)."""
    from devops_cli.ai.rag.chunker import count_chunk_tokens
    from devops_cli.config.constants import CONST_RAG_MAX_CHUNK_TOKENS

    text_file = tmp_path / "large.txt"
    row_words = " ".join(f"tokenword_{j:02d}" for j in range(25))
    text_file.write_text(
        "\n".join(f"row_{i:03d} {row_words}" for i in range(200)) + "\n",
        encoding="utf-8",
    )

    chunks = SemanticChunker(chunk_size=16_000, chunk_overlap=1_600).chunk_file(
        text_file, relative_to=tmp_path
    )

    assert len(chunks) >= 2
    assert all(count_chunk_tokens(c.content) <= CONST_RAG_MAX_CHUNK_TOKENS for c in chunks)
    assert chunks[1].start_line <= chunks[0].end_line


def _spans(path: Path, text: str, **sizes: int) -> list[tuple[int, int, str]]:
    path.write_text(text, encoding="utf-8")
    chunks = SemanticChunker(**sizes).chunk_file(path, relative_to=path.parent)
    return [(chunk.start_line, chunk.end_line, chunk.content) for chunk in chunks]


_FRONT_MATTER = "---\nsources:\n  - https://example.com/\nowner: docs\n\n---"


@pytest.mark.parametrize(
    "before",
    [
        "Text before the first heading.",
        "<!-- A comment -->\n\n[![A badge](badge.svg)](https://example.com/)",
        _FRONT_MATTER,
    ],
    ids=["text", "comment-and-badge", "front-matter"],
)
def test_the_text_before_the_first_markdown_heading_is_one_chunk(
    tmp_path: Path, before: str
) -> None:
    """The chunk belongs to no section, and each section keeps its own chunk (#11692)."""
    path = tmp_path / "guide.md"
    path.write_text(f"\n{before}\n\n# Guide\n\nIntro.\n", encoding="utf-8")
    end = 1 + len(before.splitlines())

    chunks = SemanticChunker().chunk_file(path, relative_to=tmp_path)

    assert [(c.start_line, c.end_line, c.content, c.section_path, c.doc_type) for c in chunks] == [
        (2, end, before, [], "doc"),
        (end + 2, end + 4, "# Guide\n\nIntro.", ["Guide"], "doc"),
    ]


def test_a_long_text_before_the_first_heading_is_split_into_windows(tmp_path: Path) -> None:
    lines = [f"Line {n} of the introduction." for n in range(60)]

    spans = _spans(
        tmp_path / "guide.md",
        "\n".join([*lines, "", "# Guide", "", "Intro.", ""]),
        chunk_size=100,
        chunk_overlap=0,
    )

    assert spans[-1] == (62, 64, "# Guide\n\nIntro.")
    assert len(spans) > 2
    assert "\n".join(content for _, _, content in spans[:-1]).splitlines() == lines


def test_the_opening_rule_of_front_matter_is_in_the_chunk_of_its_text(tmp_path: Path) -> None:
    """CommonMark reads short front matter as a rule and a heading. A chunk that holds only `---`
    says nothing, and each such file would give one."""
    spans = _spans(
        tmp_path / "SKILL.md", "---\nname: ask\nowner: docs\n---\n\n# Ask\n\nAsk a question.\n"
    )

    assert spans == [
        (1, 5, "---\nname: ask\nowner: docs\n---"),
        (6, 8, "# Ask\n\nAsk a question."),
    ]


def test_a_markdown_file_that_starts_with_a_heading_has_one_chunk_for_each_section(
    tmp_path: Path,
) -> None:
    spans = _spans(tmp_path / "guide.md", "\n\n# Guide\n\nIntro.\n\n## Use\n\nRun it.\n")

    assert spans == [(3, 6, "# Guide\n\nIntro."), (7, 9, "## Use\n\nRun it.")]


def test_each_piece_of_a_split_markdown_section_holds_its_section_path(tmp_path: Path) -> None:
    """The pieces differ from the section only in their id, lines and text (#11700)."""
    path = tmp_path / "guide.md"
    long = "\n".join(["## Long", "", *(f"Line {n} of the long section." for n in range(60))])
    path.write_text(f"# Guide\n\nIntro.\n\n{long}\n\n## Short\n\nRun it.\n", encoding="utf-8")
    whole = SemanticChunker().chunk_file(path, relative_to=tmp_path)

    chunks = SemanticChunker(max_tokens=100).chunk_file(path, relative_to=tmp_path)

    def fields(chunk: CodeChunk) -> dict[str, object]:
        return chunk.model_dump(exclude={"id", "start_line", "end_line", "content", "content_hash"})

    guide, section, short = whole
    assert section.section_path == ["Guide", "Long"]
    assert (chunks[0], chunks[-1]) == (guide, short)
    pieces = chunks[1:-1]
    assert len(pieces) > 2
    assert [fields(piece) for piece in pieces] == [fields(section)] * len(pieces)
    assert "\n".join(piece.content for piece in pieces) == section.content
