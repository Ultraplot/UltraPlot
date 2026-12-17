import { defineConfig } from "astro/config";
import { unified } from "@astrojs/markdown-remark";
import mdx from "@astrojs/mdx";
import sitemap from "@astrojs/sitemap";
import remarkMath from "remark-math";
import rehypeKatex from "rehype-katex";

const site =
  process.env.ASTRO_SITE ||
  process.env.READTHEDOCS_CANONICAL_URL ||
  "https://ultraplot.readthedocs.io";

function resolveBase() {
  if (process.env.ASTRO_BASE) {
    return process.env.ASTRO_BASE;
  }
  if (process.env.READTHEDOCS_CANONICAL_URL) {
    try {
      const parsed = new URL(process.env.READTHEDOCS_CANONICAL_URL);
      return parsed.pathname || "/";
    } catch {
      return "/";
    }
  }
  return "/";
}

const base = resolveBase();

// Markdown and MDX links bypass the withBase helper used in Astro components.
// Apply the same mount point at build time, including on Read the Docs previews.
function prefixContentLinks() {
  const prefix = base.replace(/\/+$/, "");
  if (!prefix) return;

  function visit(node) {
    const url = node.url;
    if (url?.startsWith("/") && !url.startsWith("//")) {
      const path = url.split(/[?#]/, 1)[0];
      if (path !== prefix && !path.startsWith(prefix + "/")) {
        node.url = prefix + url;
      }
    }
    node.children?.forEach(visit);
  }
  return visit;
}

export default defineConfig({
  site,
  base,
  trailingSlash: "ignore",
  integrations: [mdx(), sitemap()],
  markdown: {
    processor: unified({
      remarkPlugins: [remarkMath, prefixContentLinks],
      rehypePlugins: [rehypeKatex],
    }),
    shikiConfig: {
      theme: "github-dark-dimmed",
      wrap: false,
    },
  },
  vite: {
    build: {
      assetsInlineLimit: 4096,
    },
  },
});
