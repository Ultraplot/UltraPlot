#!/usr/bin/env python3
"""Verify internal links, anchors, static assets, reachability, and external links.

Crawls a built Astro static site (default: ``docs/dist``) and checks:
1. Internal ``<a href>`` links resolve to an existing page or file.
2. Internal ``#fragment`` anchors match an ``id`` attribute on the target page.
3. Internal assets (``img``, ``script``, ``link``, ``source``, ``iframe``,
   ``data-lightbox-src``) exist on disk.
4. Every HTML page (except explicitly allowed ones like ``/404.html``) is reachable
   by following internal links from ``/``.
5. No unconverted reStructuredText roles or directives leak into visible prose.
6. Optional live HTTP/HTTPS verification of external links (``--check-external``).
"""

from __future__ import annotations

import argparse
import concurrent.futures
import os
import re
import sys
import time
import urllib.error
import urllib.request
from collections import defaultdict, deque
from dataclasses import dataclass, field
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote, urljoin, urlparse

DEFAULT_ALLOWED_ORPHANS = frozenset({"/404.html"})

RST_LEAK_RE = re.compile(
    r":(?:ref|doc|class|meth|func|obj|mod|attr|data|rc|rcraw|pr|issue|commit|math):`"
    r"|\.\.\s+(?:note|warning|important|tip|hint|deprecated|versionadded|versionchanged"
    r"|seealso|image|figure|list-table|code-block)::"
)

USER_AGENT = (
    "Mozilla/5.0 (compatible; UltraPlotDocsLinkChecker/1.0; "
    "+https://github.com/ultraplot/ultraplot)"
)


class _PageParser(HTMLParser):
    """Extract element IDs, internal/external links, assets, and visible prose."""

    def __init__(self) -> None:
        super().__init__()
        self.ids: set[str] = set()
        self.links: list[tuple[str, str, str]] = []  # (tag, attr, raw_value)
        self.text_chunks: list[str] = []
        self._skip_text_depth = 0
        self.is_legacy_redirect = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        adict = {k: v for k, v in attrs if v is not None}
        if (
            tag == "meta"
            and adict.get("name", "").lower() == "ultraplot-legacy-redirect"
            and adict.get("content", "").lower() == "true"
        ):
            self.is_legacy_redirect = True
        if adict.get("id"):
            self.ids.add(adict["id"])
        if tag == "a" and adict.get("name"):
            self.ids.add(adict["name"])
        if tag in ("a", "link") and "href" in adict:
            self.links.append((tag, "href", adict["href"]))
        if tag in ("img", "script", "source", "iframe") and "src" in adict:
            self.links.append((tag, "src", adict["src"]))
        if "data-lightbox-src" in adict:
            self.links.append((tag, "data-lightbox-src", adict["data-lightbox-src"]))
        if tag in ("script", "style", "pre", "code"):
            self._skip_text_depth += 1

    def handle_endtag(self, tag: str) -> None:
        if tag in ("script", "style", "pre", "code") and self._skip_text_depth > 0:
            self._skip_text_depth -= 1

    def handle_data(self, data: str) -> None:
        if self._skip_text_depth == 0:
            self.text_chunks.append(data)


@dataclass
class LinkCheckReport:
    """Structured results from checking a built documentation site."""

    total_pages: int = 0
    total_internal_links: int = 0
    total_external_urls: int = 0
    broken_links: list[tuple[str, str, str]] = field(default_factory=list)
    broken_anchors: list[tuple[str, str, str, str]] = field(default_factory=list)
    broken_assets: list[tuple[str, str, str, str]] = field(default_factory=list)
    orphan_pages: list[str] = field(default_factory=list)
    rst_leaks: list[tuple[str, str]] = field(default_factory=list)
    broken_external: list[tuple[str, str, list[str]]] = field(default_factory=list)

    @property
    def has_internal_errors(self) -> bool:
        return bool(
            self.broken_links
            or self.broken_anchors
            or self.broken_assets
            or self.orphan_pages
            or self.rst_leaks
        )

    @property
    def has_external_errors(self) -> bool:
        return bool(self.broken_external)


def _file_to_route(path: Path, site_dir: Path) -> str:
    rel = path.relative_to(site_dir).as_posix()
    if rel == "index.html":
        return "/"
    if rel.endswith("/index.html"):
        return "/" + rel[: -len("/index.html")]
    return "/" + rel


def _resolve_target(url_path: str, site_dir: Path, base_path: str = "") -> Path | None:
    path = unquote(url_path)
    if path != base_path and not path.startswith(base_path + "/"):
        # A link outside the version prefix will miss the deployed site, even
        # when a file with the same suffix happens to exist in the build.
        return None
    clean = path.removeprefix(base_path).lstrip("/")
    if not clean:
        candidate = site_dir / "index.html"
        return candidate if candidate.is_file() else None
    exact = site_dir / clean
    if exact.is_file():
        return exact
    index_html = site_dir / clean / "index.html"
    if index_html.is_file():
        return index_html
    html_file = site_dir / (clean.rstrip("/") + ".html")
    if html_file.is_file():
        return html_file
    return None


def _check_single_external_url(url: str, timeout: float = 15.0) -> tuple[bool, str]:
    """Check one external URL with HEAD -> GET fallback and brief retry on 429/5xx."""
    # Strip fragment before sending HTTP request
    parsed = urlparse(url)
    request_url = parsed._replace(fragment="").geturl()
    headers = {
        "User-Agent": USER_AGENT,
        "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
    }

    last_reason = "unknown error"
    for attempt in range(2):
        for method in ("HEAD", "GET"):
            req = urllib.request.Request(request_url, headers=headers, method=method)
            try:
                with urllib.request.urlopen(req, timeout=timeout) as resp:
                    status = getattr(resp, "status", 200) or 200
                    if 200 <= status < 400:
                        return True, f"HTTP {status}"
                    last_reason = f"HTTP {status}"
            except urllib.error.HTTPError as exc:
                status = exc.code
                last_reason = f"HTTP {status}"
                if method == "HEAD" and status in (400, 403, 405, 500, 501):
                    continue
                if status in (429, 500, 502, 503, 504) and attempt == 0:
                    time.sleep(1.0)
                    break
                return False, last_reason
            except Exception as exc:
                last_reason = f"{type(exc).__name__}: {exc}"
                if method == "HEAD":
                    continue
                if attempt == 0:
                    time.sleep(0.5)
                    break
                return False, last_reason
    return False, last_reason


def check_site(
    site_dir: Path,
    *,
    base_path: str = "",
    allowed_orphans: set[str] | frozenset[str] = DEFAULT_ALLOWED_ORPHANS,
    check_rst_leaks: bool = True,
    check_external: bool = False,
    external_timeout: float = 15.0,
    external_concurrency: int = 12,
    ignore_external_patterns: list[str] | None = None,
) -> LinkCheckReport:
    """Crawl a built static documentation directory and validate all links."""
    site_dir = site_dir.resolve()
    if not site_dir.is_dir():
        raise FileNotFoundError(f"Built site directory not found: {site_dir}")

    html_files = sorted(site_dir.rglob("*.html"))
    report = LinkCheckReport(total_pages=len(html_files))
    if not html_files:
        return report

    pages: dict[Path, _PageParser] = {}
    for html_path in html_files:
        parser = _PageParser()
        parser.feed(html_path.read_text(encoding="utf-8", errors="replace"))
        pages[html_path] = parser

    adjacency: dict[Path, set[Path]] = defaultdict(set)
    external_urls: dict[str, set[str]] = defaultdict(set)
    base_path = ("/" + base_path.strip("/")).rstrip("/")

    for html_path, parser in pages.items():
        route = _file_to_route(html_path, site_dir)
        if html_path.name == "index.html":
            base_url = route if route.endswith("/") else route + "/"
        else:
            base_url = "/" + html_path.relative_to(site_dir).as_posix()
        base_url = base_path + base_url

        if check_rst_leaks:
            visible = "".join(parser.text_chunks)
            for match in RST_LEAK_RE.finditer(visible):
                snippet = visible[max(0, match.start() - 25) : match.end() + 35]
                snippet = " ".join(snippet.split())
                report.rst_leaks.append((route, snippet))

        for tag, attr, raw_val in parser.links:
            val = raw_val.strip()
            if not val or val.startswith(("mailto:", "tel:", "javascript:", "data:")):
                continue

            if val.startswith("//"):
                val = "https:" + val
            parsed = urlparse(val)
            if parsed.scheme in ("http", "https"):
                if tag == "a":
                    external_urls[val].add(route)
                continue

            if val.startswith("#"):
                target_file: Path | None = html_path
                fragment = unquote(val[1:])
                resolved_path = route
            else:
                joined = urljoin(base_url, val)
                jp = urlparse(joined)
                resolved_path = jp.path
                fragment = unquote(jp.fragment)
                target_file = _resolve_target(resolved_path, site_dir, base_path)

            if target_file is None:
                if tag == "a":
                    report.broken_links.append((route, val, resolved_path))
                else:
                    report.broken_assets.append(
                        (route, f"<{tag} {attr}>", val, resolved_path)
                    )
                continue

            if tag == "a":
                report.total_internal_links += 1
                if target_file in pages:
                    if (
                        parser.is_legacy_redirect
                        and pages[target_file].is_legacy_redirect
                    ):
                        report.broken_links.append(
                            (
                                route,
                                val,
                                f"redirect loop/chain -> {_file_to_route(target_file, site_dir)}",
                            )
                        )
                    adjacency[html_path].add(target_file)
                    if fragment and fragment not in pages[target_file].ids:
                        report.broken_anchors.append(
                            (
                                route,
                                val,
                                _file_to_route(target_file, site_dir),
                                fragment,
                            )
                        )

    # Check page reachability via BFS from /index.html
    root_page = site_dir / "index.html"
    if root_page.is_file():
        visited: set[Path] = {root_page}
        queue: deque[Path] = deque([root_page])
        while queue:
            current = queue.popleft()
            for neighbor in adjacency.get(current, ()):
                if neighbor not in visited:
                    visited.add(neighbor)
                    queue.append(neighbor)

        for html_path in html_files:
            if html_path not in visited:
                if pages[html_path].is_legacy_redirect:
                    continue
                route = _file_to_route(html_path, site_dir)
                if route not in allowed_orphans:
                    report.orphan_pages.append(route)

    # Optional external HTTP/HTTPS check
    ignore_res = [re.compile(pat) for pat in (ignore_external_patterns or [])]
    # Fragments never go over HTTP. Check each page once, including source
    # files referenced by hundreds of different line-number anchors.
    by_page: dict[str, set[str]] = defaultdict(set)
    for url, routes in external_urls.items():
        if not any(r.search(url) for r in ignore_res):
            by_page[url.split("#", 1)[0]].update(routes)
    urls_to_check = sorted(by_page)
    report.total_external_urls = len(urls_to_check)

    if check_external and urls_to_check:
        with concurrent.futures.ThreadPoolExecutor(
            max_workers=max(1, external_concurrency)
        ) as pool:
            future_map = {
                pool.submit(_check_single_external_url, url, external_timeout): url
                for url in urls_to_check
            }
            for fut in concurrent.futures.as_completed(future_map):
                url = future_map[fut]
                ok, reason = fut.result()
                if not ok:
                    report.broken_external.append((url, reason, sorted(by_page[url])))
        report.broken_external.sort(key=lambda item: item[0])

    return report


def format_report(report: LinkCheckReport, *, include_external: bool = False) -> str:
    """Format a human-readable summary of link check results."""
    lines = [
        f"[links] Checked {report.total_pages} HTML pages "
        f"({report.total_internal_links} internal links, "
        f"{report.total_external_urls} unique external URLs)",
        f"  Broken internal links:   {len(report.broken_links)}",
        f"  Broken internal anchors: {len(report.broken_anchors)}",
        f"  Broken static assets:    {len(report.broken_assets)}",
        f"  Orphan pages:            {len(report.orphan_pages)}",
        f"  RST syntax leaks:        {len(report.rst_leaks)}",
    ]
    if include_external:
        lines.append(f"  Broken external links:   {len(report.broken_external)}")

    if report.broken_links:
        lines.append("\nBroken internal links:")
        for src, raw, target in report.broken_links:
            lines.append(f"  - {src}: {raw} (resolved path {target!r} not found)")

    if report.broken_anchors:
        lines.append("\nBroken internal anchors:")
        for src, raw, target_route, frag in report.broken_anchors:
            lines.append(f"  - {src}: {raw} (missing #{frag} on {target_route})")

    if report.broken_assets:
        lines.append("\nBroken static assets:")
        for src, elem, raw, target in report.broken_assets:
            lines.append(
                f"  - {src}: {elem} -> {raw} (resolved path {target!r} not found)"
            )

    if report.orphan_pages:
        lines.append("\nUnreachable orphan pages:")
        for route in report.orphan_pages:
            lines.append(f"  - {route}")

    if report.rst_leaks:
        lines.append("\nUnconverted RST syntax leaks:")
        for src, snippet in report.rst_leaks:
            lines.append(f"  - {src}: {snippet!r}")

    if include_external and report.broken_external:
        lines.append("\nBroken external links:")
        for url, reason, sources in report.broken_external:
            sample = ", ".join(sources[:3])
            extra = f" (+{len(sources) - 3} more)" if len(sources) > 3 else ""
            lines.append(f"  - {url} [{reason}] <- {sample}{extra}")

    return "\n".join(lines)


def _write_github_summary(report: LinkCheckReport, *, include_external: bool) -> None:
    summary_file = os.environ.get("GITHUB_STEP_SUMMARY")
    if not summary_file:
        return
    md_lines = [
        "### UltraPlot Docs Link Check",
        "",
        f"- **Pages scanned:** {report.total_pages}",
        f"- **Broken internal links:** {len(report.broken_links)}",
        f"- **Broken internal anchors:** {len(report.broken_anchors)}",
        f"- **Broken static assets:** {len(report.broken_assets)}",
        f"- **Orphan pages:** {len(report.orphan_pages)}",
        f"- **RST syntax leaks:** {len(report.rst_leaks)}",
    ]
    if include_external:
        md_lines.append(f"- **Broken external links:** {len(report.broken_external)}")
    if include_external and report.broken_external:
        md_lines.extend(["", "#### Broken External Links", ""])
        for url, reason, sources in report.broken_external[:50]:
            sample = ", ".join(f"`{s}`" for s in sources[:3])
            md_lines.append(f"- `{url}` ({reason}) — linked from {sample}")
    md_lines.append("")
    with Path(summary_file).open("a", encoding="utf-8") as fh:
        fh.write("\n".join(md_lines))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        description="Check built Astro documentation for broken links, anchors, assets, and leaks."
    )
    parser.add_argument(
        "--site-dir",
        type=Path,
        default=Path(__file__).resolve().parent.parent / "dist",
        help="Path to the built Astro static output directory (default: docs/dist).",
    )
    parser.add_argument(
        "--base-path",
        default="",
        help="Require internal URLs to stay under this site prefix (e.g. /en/latest).",
    )
    parser.add_argument(
        "--allow-orphan",
        action="append",
        default=[],
        help="Route allowed to be unreachable from / (default always allows /404.html).",
    )
    parser.add_argument(
        "--no-rst-leak-check",
        action="store_true",
        help="Disable checking visible text for leaked RST roles/directives.",
    )
    parser.add_argument(
        "--check-external",
        action="store_true",
        help="Also verify external HTTP/HTTPS links live over the network.",
    )
    parser.add_argument(
        "--external-timeout",
        type=float,
        default=15.0,
        help="Timeout in seconds for each external HTTP request (default: 15).",
    )
    parser.add_argument(
        "--external-concurrency",
        type=int,
        default=12,
        help="Concurrent worker threads for external link checking (default: 12).",
    )
    parser.add_argument(
        "--ignore-external-pattern",
        action="append",
        default=[],
        help="Regex pattern of external URLs to skip during --check-external.",
    )
    args = parser.parse_args(argv)

    allowed_orphans = set(DEFAULT_ALLOWED_ORPHANS) | set(args.allow_orphan)
    report = check_site(
        args.site_dir,
        base_path=args.base_path,
        allowed_orphans=allowed_orphans,
        check_rst_leaks=not args.no_rst_leak_check,
        check_external=args.check_external,
        external_timeout=args.external_timeout,
        external_concurrency=args.external_concurrency,
        ignore_external_patterns=args.ignore_external_pattern,
    )
    print(format_report(report, include_external=args.check_external))
    _write_github_summary(report, include_external=args.check_external)

    if report.has_internal_errors or (
        args.check_external and report.has_external_errors
    ):
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
