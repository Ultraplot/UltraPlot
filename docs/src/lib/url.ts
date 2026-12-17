/**
 * Prefix site-root paths with Astro's configured `BASE_URL` so the docs
 * work both at `/` (local dev, custom domain) and under a subpath such as
 * `/en/latest/` on Read the Docs.
 */
export function withBase(path: string): string {
  if (!path) return path;
  if (
    path.startsWith("http://") ||
    path.startsWith("https://") ||
    path.startsWith("mailto:") ||
    path.startsWith("#") ||
    path.startsWith("data:")
  ) {
    return path;
  }

  const base = (import.meta.env.BASE_URL || "/").replace(/\/+$/, "");
  const clean = path.startsWith("/") ? path : `/${path}`;
  return `${base}${clean}` || "/";
}

export function stripBase(pathname: string): string {
  const base = (import.meta.env.BASE_URL || "/").replace(/\/+$/, "");
  let stripped = pathname;
  if (base && stripped.startsWith(base)) {
    stripped = stripped.slice(base.length) || "/";
  }
  return stripped.replace(/\/+$/, "") || "/";
}

export function isActivePath(currentPathname: string, targetHref: string): boolean {
  const cur = stripBase(currentPathname);
  const tgt = targetHref.split("#")[0].replace(/\/+$/, "") || "/";
  if (tgt === "/") return cur === "/";
  return cur === tgt || cur.startsWith(`${tgt}/`);
}
