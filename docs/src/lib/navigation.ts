export type SectionTone = "start" | "guide" | "advanced" | "ref";

export interface NavItem {
  label: string;
  href: string;
  badge?: string;
}

export interface NavSection {
  title: string;
  tone: SectionTone;
  items: NavItem[];
}

export const TOP_NAV: NavItem[] = [
  { label: "Guides", href: "/guides/first_figure" },
  { label: "Plot Types", href: "/plot-types" },
  { label: "Gallery", href: "/gallery" },
  { label: "API", href: "/api" },
  { label: "Cheatsheet", href: "/cheatsheet" },
  { label: "Aliases", href: "/aliases" },
];

export const SIDEBAR_SECTIONS: NavSection[] = [
  {
    title: "Getting started",
    tone: "start",
    items: [
      { label: "Installation", href: "/install" },
      { label: "Why UltraPlot?", href: "/why" },
      { label: "Matplotlib comparison", href: "/guides/why_ultraplot" },
      { label: "Your first figure", href: "/guides/first_figure" },
      { label: "Using UltraPlot", href: "/usage" },
      { label: "Everyday recipes", href: "/guides/recipes" },
      { label: "Visual gallery", href: "/gallery" },
      { label: "Cheat sheet", href: "/cheatsheet" },
      { label: "MCP server", href: "/mcp" },
    ],
  },
  {
    title: "User guide",
    tone: "guide",
    items: [
      { label: "The basics", href: "/guides/basics" },
      { label: "Plot types", href: "/plot-types" },
      { label: "Subplots & layouts", href: "/guides/subplots" },
      { label: "Cartesian plots", href: "/guides/cartesian" },
      { label: "Data-aware plotting", href: "/guides/data_aware" },
      { label: "Networks & graphs", href: "/guides/networks" },
      { label: "Colorbars & legends", href: "/guides/colorbars_legends" },
      { label: "Colormaps", href: "/guides/colormaps" },
      { label: "1D plotting", href: "/guides/1dplots" },
      { label: "2D plotting", href: "/guides/2dplots" },
    ],
  },
  {
    title: "Advanced guides",
    tone: "advanced",
    items: [
      { label: "Projections & maps", href: "/guides/projections" },
      { label: "Insets & panels", href: "/guides/insets_panels" },
      { label: "Statistical plotting", href: "/guides/stats" },
      { label: "Configuration (rc)", href: "/configuration" },
      { label: "Fonts & typography", href: "/guides/fonts" },
      { label: "Property cycles", href: "/guides/cycles" },
      { label: "Colors", href: "/guides/colors" },
    ],
  },
  {
    title: "Reference",
    tone: "ref",
    items: [
      { label: "API reference", href: "/api" },
      { label: "Visual alias explorer", href: "/aliases" },
      { label: "Keyword vocabulary", href: "/keyword-aliases" },
      { label: "Lazy loading", href: "/lazy-loading" },
      { label: "External links", href: "/external-links" },
      { label: "FAQ", href: "/faq" },
      { label: "What's new", href: "/whats-new" },
      { label: "Contributing", href: "/contributing" },
      { label: "About UltraPlot", href: "/about" },
    ],
  },
];

export function getSectionTone(section?: string, currentPath?: string): SectionTone {
  const s = (section || "").trim().toLowerCase();
  if (s.startsWith("getting started") || s.startsWith("gallery")) return "start";
  if (s.startsWith("user guide") || s === "guides") return "guide";
  if (s.startsWith("advanced")) return "advanced";
  if (s.startsWith("reference") || s.startsWith("api")) return "ref";

  if (currentPath) {
    const clean = currentPath.replace(/\/+$/, "") || "/";
    for (const group of SIDEBAR_SECTIONS) {
      if (
        group.items.some(
          (item) => clean === item.href || (item.href !== "/" && clean.startsWith(`${item.href}/`))
        )
      ) {
        return group.tone;
      }
    }
  }
  return "start";
}

export function getPrevNext(currentPath: string): {
  prev: NavItem | null;
  next: NavItem | null;
} {
  const flat = SIDEBAR_SECTIONS.flatMap((s) => s.items);
  const clean = currentPath.replace(/\/+$/, "") || "/";
  const idx = flat.findIndex((item) => item.href === clean);
  if (idx === -1) return { prev: null, next: null };
  return {
    prev: idx > 0 ? flat[idx - 1] : null,
    next: idx < flat.length - 1 ? flat[idx + 1] : null,
  };
}
