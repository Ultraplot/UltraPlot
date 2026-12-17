export interface RtdVersionItem {
  slug: string;
  label: string;
  url: string;
  current: boolean;
}

export interface ParsedRtdVersions {
  currentSlug: string;
  versions: RtdVersionItem[];
}

export const RTD_SWITCHER_READY_CLASS = "uplt-rtd-switcher-ready";

export function isSafeVersionUrl(url: unknown): url is string {
  if (typeof url !== "string") return false;
  const trimmed = url.trim();
  if (!trimmed) return false;
  if (trimmed.startsWith("/") && !trimmed.startsWith("//")) return true;
  return trimmed.startsWith("https://") || trimmed.startsWith("http://");
}

export function extractRtdPayload(eventOrData: unknown): Record<string, unknown> | null {
  if (!eventOrData || typeof eventOrData !== "object") return null;
  const maybeEvent = eventOrData as { detail?: unknown };
  const source =
    "detail" in maybeEvent && maybeEvent.detail !== undefined ? maybeEvent.detail : eventOrData;
  if (!source || typeof source !== "object") return null;

  const detailObj = source as { data?: unknown };
  if (typeof detailObj.data === "function") {
    try {
      const resolved = (detailObj.data as () => unknown)();
      return resolved && typeof resolved === "object"
        ? (resolved as Record<string, unknown>)
        : null;
    } catch {
      return null;
    }
  }
  if (detailObj.data && typeof detailObj.data === "object") {
    return detailObj.data as Record<string, unknown>;
  }
  return source as Record<string, unknown>;
}

export function parseRtdVersions(raw: unknown): ParsedRtdVersions | null {
  const payload = extractRtdPayload(raw);
  if (!payload) return null;

  const versionsBlock = payload.versions;
  if (!versionsBlock || typeof versionsBlock !== "object") return null;

  const { active, current } = versionsBlock as {
    active?: unknown;
    current?: {
      slug?: unknown;
      verbose_name?: unknown;
      url?: unknown;
      urls?: { documentation?: unknown } | null;
    } | null;
  };
  if (!Array.isArray(active) || active.length === 0) return null;

  const rawCurrentSlug =
    current && typeof current.slug === "string" ? current.slug.trim() : "";

  const seen = new Set<string>();
  const items: RtdVersionItem[] = [];

  for (const entry of active) {
    if (!entry || typeof entry !== "object") continue;
    const rec = entry as {
      slug?: unknown;
      verbose_name?: unknown;
      url?: unknown;
      urls?: { documentation?: unknown } | null;
    };
    const slug = typeof rec.slug === "string" ? rec.slug.trim() : "";
    if (!slug || seen.has(slug)) continue;

    const rawUrl = rec.urls?.documentation ?? rec.url;
    if (!isSafeVersionUrl(rawUrl)) continue;

    const label =
      typeof rec.verbose_name === "string" && rec.verbose_name.trim()
        ? rec.verbose_name.trim()
        : slug;

    seen.add(slug);
    items.push({
      slug,
      label,
      url: rawUrl.trim(),
      current: false,
    });
  }

  if (items.length === 0) return null;

  // On Read the Docs PR previews (e.g. external version "607"), versions.current
  // is absent from versions.active. Prepend it when it has a valid documentation URL.
  if (rawCurrentSlug && !seen.has(rawCurrentSlug)) {
    const currentUrl = current?.urls?.documentation ?? current?.url;
    if (isSafeVersionUrl(currentUrl)) {
      const currentLabel =
        typeof current?.verbose_name === "string" && current.verbose_name.trim()
          ? current.verbose_name.trim()
          : rawCurrentSlug;
      items.unshift({
        slug: rawCurrentSlug,
        label: currentLabel,
        url: currentUrl.trim(),
        current: true,
      });
      seen.add(rawCurrentSlug);
    }
  }

  const matchedCurrent = items.find((item) => item.slug === rawCurrentSlug);
  const currentSlug = matchedCurrent ? matchedCurrent.slug : rawCurrentSlug || items[0].slug;
  for (const item of items) {
    item.current = item.slug === currentSlug;
  }

  return { currentSlug, versions: items };
}

export function mountRtdSwitcher(
  root: HTMLElement,
  parsed: ParsedRtdVersions,
  navigate: (url: string) => void = (url) => window.location.assign(url)
): boolean {
  const select = root.querySelector<HTMLSelectElement>("[data-rtd-select]");
  if (!select || parsed.versions.length === 0) return false;

  const doc = root.ownerDocument;
  select.replaceChildren();

  let selectedUrl = "";
  for (const version of parsed.versions) {
    const option = doc.createElement("option");
    option.value = version.url;
    option.textContent = version.label;
    option.dataset.rtdSlug = version.slug;
    if (version.current) {
      option.selected = true;
      selectedUrl = version.url;
    }
    select.appendChild(option);
  }

  if (select.children.length === 0) return false;

  if (selectedUrl) {
    select.value = selectedUrl;
  } else {
    selectedUrl = parsed.versions[0].url;
    select.value = selectedUrl;
  }
  select.dataset.rtdCurrentUrl = selectedUrl;

  if (root.dataset.rtdBound !== "true") {
    root.dataset.rtdBound = "true";
    select.addEventListener("change", () => {
      const nextUrl = select.value;
      if (!isSafeVersionUrl(nextUrl) || nextUrl === select.dataset.rtdCurrentUrl) {
        return;
      }
      navigate(nextUrl);
    });
  }

  root.hidden = false;
  return true;
}

export function initRtdVersionSwitchers(
  doc: Document = document,
  win: Window & Record<string, unknown> = window as unknown as Window & Record<string, unknown>,
  navigate?: (url: string) => void
): void {
  const roots = Array.from(doc.querySelectorAll<HTMLElement>("[data-rtd-switcher]"));
  if (roots.length === 0) return;

  const applyPayload = (raw: unknown): boolean => {
    const parsed = parseRtdVersions(raw);
    if (!parsed) return false;

    let mountedCount = 0;
    for (const root of roots) {
      if (mountRtdSwitcher(root, parsed, navigate)) {
        mountedCount += 1;
      }
    }

    if (mountedCount > 0) {
      doc.documentElement.classList.add(RTD_SWITCHER_READY_CLASS);
      return true;
    }
    return false;
  };

  // Single-listener contract: BaseLayout's early <head> listener invokes this
  // callback on late events and buffers early payloads on __upltRtdAddonsPayload.
  win.__upltRtdApplyPayload = applyPayload;

  const existing =
    win.__upltRtdAddonsPayload ??
    (win.ReadTheDocsAddons as { data?: unknown } | undefined)?.data ??
    (win.readthedocs as { addons?: { data?: unknown } } | undefined)?.addons?.data;
  if (existing) {
    applyPayload(existing);
  }
}
