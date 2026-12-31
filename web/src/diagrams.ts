import { watch } from "vue";
import { resolveChartPalette, themeRevision, type ChartPalette } from "./theme";

/** The functions of Mermaid that a docs page calls. The page loads the library (#11807). */
interface MermaidLibrary {
  initialize(config: Record<string, unknown>): void;
  render(id: string, source: string): Promise<{ svg: string }>;
}

declare global {
  interface Window {
    mermaid?: MermaidLibrary;
  }
}

interface Diagram {
  number: number;
  /** The code block of the page that holds the source. */
  block: HTMLElement;
  /** The scroll box that gets the drawing. */
  view: HTMLElement;
}

function element(tag: string, attributes: Record<string, string>): HTMLElement {
  const node = document.createElement(tag);
  for (const [name, value] of Object.entries(attributes)) node.setAttribute(name, value);
  return node;
}

/**
 * The theme variables of the Mermaid theme `base`, from the token CSS variables. The theme derives
 * the others. Those it would derive with low contrast, with no token, or under 12 px are here too.
 */
function themeVariables(
  { bg, surface, border, fg, muted }: ChartPalette,
  darkMode: boolean,
): Record<string, unknown> {
  return {
    darkMode,
    background: bg,
    textColor: fg,
    lineColor: muted,
    primaryColor: surface,
    primaryBorderColor: border,
    primaryTextColor: fg,
    secondaryColor: bg,
    secondaryBorderColor: border,
    secondaryTextColor: fg,
    tertiaryColor: bg,
    tertiaryBorderColor: border,
    tertiaryTextColor: fg,
    edgeLabelBackground: bg,
    sequenceNumberColor: bg,
    noteBkgColor: surface,
    noteBorderColor: border,
    noteTextColor: fg,
    branchLabelColor: fg,
    commitLabelFontSize: "12px",
    tagLabelFontSize: "12px",
  };
}

/**
 * The Mermaid fences of the page. The name of a drawing holds its number and the nearest heading
 * before it, so it tells what the drawing shows (rule D12 of docs/DESIGN.md, #12142).
 */
function findDiagrams(): Diagram[] {
  const diagrams: Diagram[] = [];
  let heading = "";
  for (const node of document.querySelectorAll<HTMLElement>(
    ".docs-site__prose :is(h1, h2, h3, h4, h5, h6, code.language-mermaid)",
  )) {
    if (node.localName !== "code") {
      heading = `: ${(node.textContent ?? "").trim()}`;
      continue;
    }
    const number = diagrams.length + 1;
    const name = `Diagram ${number}${heading}`;
    const view = element("div", { tabindex: "0", role: "region", "aria-label": name });
    diagrams.push({ number, block: node.parentElement as HTMLElement, view });
  }
  return diagrams;
}

/** Put the drawing in the place of the code block, and the code block in a closed box after it. */
function show({ number, block, view }: Diagram, svg: string): void {
  view.innerHTML = svg;
  const drawing = view.querySelector("svg");
  // Mermaid makes the drawing as wide as its box. With its own width, its text does not shrink.
  drawing?.setAttribute("width", String(drawing.viewBox.baseVal.width));
  if (view.isConnected) return;
  const frame = element("figure", { class: "docs-site__diagram" });
  const source = element("details", {});
  const summary = element("summary", {});
  summary.textContent = `Source of diagram ${number}`;
  block.replaceWith(frame);
  source.append(summary, block);
  frame.append(view, source);
}

/**
 * Draw each Mermaid fence of a docs page when the library of the page is there, and again when the
 * theme changes. A diagram that Mermaid cannot read, and each diagram of a page that gets no
 * library, stays a code block.
 */
export function hydrateDiagrams(): void {
  const library = document.getElementById("docs-site-mermaid");
  if (!library) return;
  const diagrams = findDiagrams();

  let drawn: boolean | null = null;
  const draw = async () => {
    const mermaid = window.mermaid;
    const dark = document.documentElement.classList.contains("dark");
    if (!mermaid || dark === drawn) return;
    drawn = dark;
    const palette = resolveChartPalette();
    // Mermaid measures each label, so the font of the labels comes first.
    await document.fonts.load(`1rem ${palette.sans}`).catch(() => []);
    mermaid.initialize({
      startOnLoad: false,
      securityLevel: "strict",
      suppressErrorRendering: true,
      look: "classic",
      theme: "base",
      // Here, not in `themeVariables`: a sequence diagram measures its text with this font.
      fontFamily: palette.sans,
      themeVariables: themeVariables(palette, dark),
    });
    for (const diagram of diagrams) {
      const id = `docs-site-diagram-${diagram.number}-${dark ? "dark" : "light"}`;
      try {
        const { svg } = await mermaid.render(id, diagram.block.textContent ?? "");
        // The theme changed during the drawing, and that change draws each diagram again.
        if (dark !== drawn) return;
        show(diagram, svg);
      } catch (err) {
        console.error(`Failed to draw diagram ${diagram.number}:`, err);
      }
    }
  };

  library.addEventListener("load", () => void draw(), { once: true });
  watch(themeRevision, draw);
}
