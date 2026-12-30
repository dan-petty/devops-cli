---
status: accepted
date: 2026-12-30
decision-makers: [owner]
issue: 12137
kind: tool
body-hash: efc0cbd1c0cbda675e12f7d3fe05e440878c02cc5d7d3554d765b44726964d0b
---

# Technoscaper draws the pictures of the projects

## Context and Problem Statement

The owner asked to formalize the design patterns of dan-petty/technoscaper and to apply them to each dan-petty repository and artifact (#12137). The design spec has rules for charts and tables, but none for a drawing, an icon or a preview picture. No page of the project except technoscaper has an illustration with depth. Which tool draws these pictures, and does the look of technoscaper replace the page frame?

## Decision Drivers

- One text in git is the source of a drawing, and GitHub shows it with no tool.
- One look serves each repository, in a light and a dark theme.
- The project builds no renderer of its own when a tool exists.
- A dashboard, a table and a terminal stay easy to read.

## Considered Options

- **Technoscaper draws Mermaid text, and the phosphor layer stays the page frame**: chosen.
- **The look of technoscaper replaces the page frame**: rejected, because its frame is for one large drawing with a panel. A survey of 70 surface entries on 2026-12-30 found that depth makes dashboards, tables, logs, the resume and terminal output harder to read.
- **A new tool that projects models to SVG**: rejected, because technoscaper already draws the pictures, and a second renderer needs the same icons again.
- **Isoflow**: rejected, because a person draws in its editor, so Mermaid text is not the source. Its last push was on 2025-09-17.
- **D2**: rejected, because it reads its own language, and GitHub does not draw it.
- **Isomer**: rejected, because it is a library of shapes for a canvas with no diagram and no icons. Its last push was on 2022-04-20.

## Decision Outcome

Chosen option: "Technoscaper draws Mermaid text, and the phosphor layer stays the page frame", because one Mermaid text gives the diagram on GitHub and the two pictures. A trial on 2026-12-30 drew the parts of devops-cli, infra and danielpetty.com in both styles, with software rendering and no code change.

- **Pair.** The style Axonometric is the picture of the light theme, and the style Phosphor is the picture of the dark theme. The style Phosphor has the values of `color.phosphor`, `color.amber` and `color.screen`.
- **Rules.** `docs/DESIGN.md` holds the drawing rules D1 to D13, the fact rules F1 to F8 and the page rules P1 to P7.
- **Limit.** The table "Where a drawing is used" of `docs/DESIGN.md` names the surfaces with a drawing. Each other surface takes the rules and no drawing.
- **Output.** The pictures are files in git beside their text and its hash. No page needs technoscaper to show a picture.

### Consequences

- Good, because the projects get one recognizable look with no new renderer.
- Good, because the text stays readable on GitHub, for a screen reader and for an agent.
- Bad, because a picture is a PNG file: it does not follow a change of the tokens.
- Bad, because the Vue renderer of the docs sites cannot show a pair yet.
- Bad, because a person or an agent must look at each picture. A word that technoscaper does not know gives a plain box.

### Confirmation

- `tests/design/test_design_spec.py` checks the numbers of the rules and the chroma of each ground.
- `sha256sum --check` finds a picture that is older than its text.
- `tests/invariants/test_adr_records.py` checks this record.

## Leaving the Tool

Interface: Mermaid `flowchart` text in, two PNG files out. The adapter is the section "Make a picture" of `docs/DESIGN.md`.

Revisit when: technoscaper stops reading Mermaid text, or the pictures need a size or a theme that its two styles cannot give.

Exit cost: new pictures from the same texts with another tool. The texts, the rules and the pages stay.

## More Information

- Issue #12137, and [ADR 0024](0024-the-project-owns-its-design-tokens-in-the-dtcg-format-and-style-dictionary-builds-them.md) for the design base.
- Change: `openspec/changes/archive/2026-12-30-12137-drawing-rules/`.
