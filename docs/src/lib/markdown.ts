import { withBase } from "./url";

// An external URL can itself contain a parenthesized term, e.g. Em_(typography).
const inlineLink = /\[([^\]]+)\]\(((?:[^()\s]|\([^()\s]*\))+)\)/g;

function escapeHtml(text: string): string {
  return text
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

/**
 * Strip Markdown syntax cleanly to plain text (preserving link labels, removing URLs).
 */
export function stripMarkdownToPlain(md: string): string {
  if (!md) return "";
  return md
    .replace(inlineLink, "$1")
    .replace(/``([^`]+)``|`([^`]+)`/g, (_m, a, b) => a ?? b ?? "")
    .replace(/\*\*([^*]+)\*\*/g, "$1")
    .replace(/(?<!\*)\*([^*\n]+)\*(?!\*)/g, "$1")
    .replace(/\s+--\s+/g, " — ")
    .replace(/\s+/g, " ")
    .trim();
}

/**
 * Format a setuptools-scm version string (e.g. "2.7.1.dev5+g722a872d4") cleanly for UI chrome.
 */
export function formatShortVersion(raw?: string): string {
  if (!raw) return "2.7";
  const m = raw.match(/^(\d+\.\d+(?:\.\d+)?)/);
  return m ? m[1] : raw;
}

/**
 * Render inline Markdown (code spans, links, strong, emphasis, kbd) safely to HTML.
 * Pass `allowLinks = false` when rendering inside a parent `<a>` card to avoid invalid nested anchors.
 */
export function renderInlineMarkdown(md: string, options?: { allowLinks?: boolean }): string {
  if (!md) return "";
  const allowLinks = options?.allowLinks ?? true;

  const codeTokens: string[] = [];
  let text = md.replace(/``([^`]+)``|`([^`]+)`/g, (_m, dbl, sgl) => {
    const raw = (dbl ?? sgl ?? "").trim();
    const idx = codeTokens.length;
    codeTokens.push(`<code>${escapeHtml(raw)}</code>`);
    return `\x00C${idx}\x00`;
  });

  // Preserve safe <kbd>...</kbd> and <sup>...</sup> tags
  const tagTokens: string[] = [];
  text = text.replace(/<(kbd|sup|sub)>(.*?)<\/\1>/gi, (_m, tag, inner) => {
    const idx = tagTokens.length;
    tagTokens.push(`<${tag.toLowerCase()}>${escapeHtml(inner)}</${tag.toLowerCase()}>`);
    return `\x00T${idx}\x00`;
  });

  text = escapeHtml(text);

  // Convert RST-style double hyphen separators outside code spans into clean em-dashes
  text = text.replace(/ -- /g, " — ");

  // Markdown links `[label](href)` (including links whose label contains a code token)
  text = text.replace(inlineLink, (_m, label, href) => {
    if (!allowLinks) return label;
    const resolved = withBase(href);
    const isExt = /^https?:\/\//i.test(resolved);
    const attrs = isExt ? ' target="_blank" rel="noopener noreferrer"' : "";
    return `<a href="${escapeHtml(resolved)}"${attrs}>${label}</a>`;
  });

  // Bold and italic
  text = text.replace(/\*\*([^*]+)\*\*/g, "<strong>$1</strong>");
  text = text.replace(/(?<!\*)\*([^*\n]+)\*(?!\*)/g, "<em>$1</em>");

  // Restore tokens
  text = text.replace(/\x00C(\d+)\x00/g, (_m, i) => codeTokens[Number(i)] || "");
  text = text.replace(/\x00T(\d+)\x00/g, (_m, i) => tagTokens[Number(i)] || "");
  return text;
}

/**
 * Render block-level Markdown from generated JSON (paragraphs, headings, lists,
 * callout blocks, fenced code blocks, and GFM tables) to clean semantic HTML.
 */
export function renderBlockMarkdown(md: string): string {
  if (!md) return "";
  const lines = md.replace(/\r\n/g, "\n").split("\n");
  const out: string[] = [];
  let i = 0;

  while (i < lines.length) {
    const line = lines[i];
    const trimmed = line.trim();

    if (!trimmed) {
      i++;
      continue;
    }

    // Pass through already-formatted callout asides
    if (trimmed.startsWith('<aside class="uplt-callout')) {
      const asideLines: string[] = [line];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("</aside>")) {
        asideLines.push(lines[i]);
        i++;
      }
      if (i < lines.length) {
        asideLines.push(lines[i]);
        i++;
      }
      const openTag = asideLines[0];
      const titleLine = asideLines[1]?.trim().startsWith('<p class="uplt-callout-title">')
        ? asideLines[1]
        : "";
      const bodyStart = titleLine ? 2 : 1;
      const bodyRaw = asideLines.slice(bodyStart, -1).join("\n").trim();
      out.push(`${openTag}${titleLine}${renderBlockMarkdown(bodyRaw)}</aside>`);
      continue;
    }

    // Skip span anchor markers cleanly
    if (/^<span id="[^"]+"><\/span>$/.test(trimmed)) {
      out.push(trimmed);
      i++;
      continue;
    }

    // Fenced code blocks
    const fence = trimmed.match(/^```(\w*)/);
    if (fence) {
      const lang = fence[1] || "python";
      const codeLines: string[] = [];
      i++;
      while (i < lines.length && !lines[i].trim().startsWith("```")) {
        codeLines.push(lines[i]);
        i++;
      }
      if (i < lines.length) i++;
      out.push(
        `<pre class="uplt-inline-codeblock" data-lang="${escapeHtml(lang)}"><code>${escapeHtml(
          codeLines.join("\n")
        )}</code></pre>`
      );
      continue;
    }

    // Headings
    const hMatch = trimmed.match(/^(#{1,6})\s+(.+)$/);
    if (hMatch) {
      const lvl = Math.min(6, hMatch[1].length);
      out.push(`<h${lvl}>${renderInlineMarkdown(hMatch[2])}</h${lvl}>`);
      i++;
      continue;
    }

    // GFM tables
    if (trimmed.startsWith("|") && i + 1 < lines.length && /^\|\s*---/.test(lines[i + 1].trim())) {
      const headerCells = trimmed
        .slice(1, -1)
        .split("|")
        .map((c) => `<th>${renderInlineMarkdown(c.trim())}</th>`)
        .join("");
      i += 2;
      const bodyRows: string[] = [];
      while (i < lines.length && lines[i].trim().startsWith("|")) {
        const cells = lines[i]
          .trim()
          .slice(1, -1)
          .split("|")
          .map((c) => `<td>${renderInlineMarkdown(c.trim())}</td>`)
          .join("");
        bodyRows.push(`<tr>${cells}</tr>`);
        i++;
      }
      out.push(
        `<div class="uplt-table-wrap"><table><thead><tr>${headerCells}</tr></thead><tbody>${bodyRows.join(
          ""
        )}</tbody></table></div>`
      );
      continue;
    }

    // Unordered list
    if (/^[-*+]\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^[-*+]\s+/.test(lines[i].trim())) {
        items.push(`<li>${renderInlineMarkdown(lines[i].trim().replace(/^[-*+]\s+/, ""))}</li>`);
        i++;
      }
      out.push(`<ul>${items.join("")}</ul>`);
      continue;
    }

    // Ordered list
    if (/^\d+\.\s+/.test(trimmed)) {
      const items: string[] = [];
      while (i < lines.length && /^\d+\.\s+/.test(lines[i].trim())) {
        items.push(`<li>${renderInlineMarkdown(lines[i].trim().replace(/^\d+\.\s+/, ""))}</li>`);
        i++;
      }
      out.push(`<ol>${items.join("")}</ol>`);
      continue;
    }

    // Paragraph
    const para: string[] = [];
    while (
      i < lines.length &&
      lines[i].trim() &&
      !lines[i].trim().startsWith("```") &&
      !lines[i].trim().startsWith("#") &&
      !lines[i].trim().startsWith("<aside") &&
      !/^[-*+]\s+/.test(lines[i].trim()) &&
      !/^\d+\.\s+/.test(lines[i].trim())
    ) {
      para.push(lines[i].trim());
      i++;
    }
    out.push(`<p>${renderInlineMarkdown(para.join(" "))}</p>`);
  }

  return out.join("\n");
}
