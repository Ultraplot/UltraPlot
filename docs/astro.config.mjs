import { defineConfig } from "astro/config";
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

export default defineConfig({
  site,
  base: resolveBase(),
  trailingSlash: "ignore",
  integrations: [mdx(), sitemap()],
  markdown: {
    remarkPlugins: [remarkMath],
    rehypePlugins: [rehypeKatex],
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
