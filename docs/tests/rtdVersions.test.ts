import assert from "node:assert/strict";
import test from "node:test";
import {
  RTD_SWITCHER_READY_CLASS,
  extractRtdPayload,
  initRtdVersionSwitchers,
  isSafeVersionUrl,
  mountRtdSwitcher,
  parseRtdVersions,
} from "../src/lib/rtdVersions.ts";

type Listener = (ev: any) => void;

class FakeEl {
  tagName: string;
  textContent = "";
  value = "";
  selected = false;
  hidden = false;
  dataset: Record<string, string> = {};
  children: FakeEl[] = [];
  listeners: Record<string, Listener[]> = {};
  ownerDocument: FakeDoc;
  classList = {
    set: new Set<string>(),
    add: (c: string) => this.classList.set.add(c),
    contains: (c: string) => this.classList.set.has(c),
  };
  constructor(tag: string, doc: FakeDoc) {
    this.tagName = tag;
    this.ownerDocument = doc;
  }
  appendChild(child: FakeEl) {
    this.children.push(child);
    return child;
  }
  replaceChildren() {
    this.children = [];
  }
  addEventListener(type: string, fn: Listener) {
    (this.listeners[type] ||= []).push(fn);
  }
  dispatch(type: string, ev: any = {}) {
    for (const fn of this.listeners[type] || []) fn(ev);
  }
  querySelector(sel: string): FakeEl | null {
    if (sel === "[data-rtd-select]") return this.children[0] ?? null;
    return null;
  }
}

class FakeDoc {
  documentElement = new FakeEl("html", this);
  roots: FakeEl[] = [];
  createElement(tag: string) {
    return new FakeEl(tag, this);
  }
  querySelectorAll(sel: string) {
    return sel === "[data-rtd-switcher]" ? this.roots : [];
  }
}

function makeSwitcherDom(withSelect = true) {
  const doc = new FakeDoc();
  const root = new FakeEl("div", doc);
  root.hidden = true;
  const select = withSelect ? new FakeEl("select", doc) : null;
  if (select) root.appendChild(select);
  doc.roots.push(root);
  return { doc, root, select };
}

test("isSafeVersionUrl accepts relative and http(s) URLs and rejects unsafe schemes", () => {
  assert.equal(isSafeVersionUrl("/en/latest/"), true);
  assert.equal(isSafeVersionUrl("https://ultraplot.readthedocs.io/en/stable/"), true);
  assert.equal(isSafeVersionUrl("http://localhost:4321/en/preview/"), true);
  assert.equal(isSafeVersionUrl("//evil.example/en/latest/"), false);
  assert.equal(isSafeVersionUrl("javascript:alert(1)"), false);
  assert.equal(isSafeVersionUrl("data:text/html,hi"), false);
  assert.equal(isSafeVersionUrl(""), false);
  assert.equal(isSafeVersionUrl("   "), false);
  assert.equal(isSafeVersionUrl(null), false);
});

test("extractRtdPayload handles CustomEvent detail.data(), detail.data, detail, and raw objects", () => {
  const sample = { versions: { active: [] } };
  assert.deepEqual(extractRtdPayload({ detail: { data: () => sample } }), sample);
  assert.deepEqual(extractRtdPayload({ detail: { data: sample } }), sample);
  assert.deepEqual(extractRtdPayload({ detail: sample }), sample);
  assert.deepEqual(extractRtdPayload(sample), sample);
  assert.equal(extractRtdPayload({ detail: { data: () => null } }), null);
  assert.equal(
    extractRtdPayload({
      detail: {
        data: () => {
          throw new Error("boom");
        },
      },
    }),
    null
  );
  assert.equal(extractRtdPayload({ detail: "not-an-object" }), null);
  assert.equal(extractRtdPayload(null), null);
});

test("parseRtdVersions parses standard latest payload and deduplicates active entries", () => {
  const parsed = parseRtdVersions({
    detail: {
      data: () => ({
        versions: {
          current: {
            slug: "latest",
            urls: { documentation: "https://ultraplot.readthedocs.io/en/latest/" },
          },
          active: [
            null,
            { slug: 123, url: "/en/invalid/" },
            {
              slug: "latest",
              verbose_name: "Latest",
              urls: { documentation: "https://ultraplot.readthedocs.io/en/latest/" },
            },
            {
              slug: "latest",
              urls: { documentation: "https://ultraplot.readthedocs.io/en/latest/" },
            },
            {
              slug: "stable",
              url: "/en/stable/",
            },
          ],
        },
      }),
    },
  });
  assert.ok(parsed);
  assert.equal(parsed.currentSlug, "latest");
  assert.deepEqual(
    parsed.versions.map((v) => [v.slug, v.label, v.current, v.url]),
    [
      ["latest", "Latest", true, "https://ultraplot.readthedocs.io/en/latest/"],
      ["stable", "stable", false, "/en/stable/"],
    ]
  );
});

test("parseRtdVersions prepends PR preview current slug with usable URL and verbose_name", () => {
  const parsed = parseRtdVersions({
    versions: {
      current: {
        slug: "607",
        verbose_name: "PR 607",
        url: "https://ultraplot--607.org.readthedocs.build/en/607/",
        type: "external",
      },
      active: [
        {
          slug: "latest",
          urls: { documentation: "https://ultraplot.readthedocs.io/en/latest/" },
        },
        {
          slug: "stable",
          urls: { documentation: "https://ultraplot.readthedocs.io/en/stable/" },
        },
      ],
    },
  });
  assert.ok(parsed);
  assert.equal(parsed.currentSlug, "607");
  assert.deepEqual(
    parsed.versions.map((v) => [v.slug, v.label, v.current]),
    [
      ["607", "PR 607", true],
      ["latest", "latest", false],
      ["stable", "stable", false],
    ]
  );
});

test("parseRtdVersions rejects incomplete current-version, missing current, empty, and unsafe payloads", () => {
  assert.equal(parseRtdVersions(null), null);
  assert.equal(parseRtdVersions({}), null);
  assert.equal(parseRtdVersions({ versions: { active: [] } }), null);

  // Missing versions.current
  assert.equal(
    parseRtdVersions({
      versions: {
        active: [{ slug: "latest", url: "/en/latest/" }],
      },
    }),
    null
  );

  // Incomplete PR preview current slug absent from active and without usable URL
  assert.equal(
    parseRtdVersions({
      versions: {
        current: { slug: "607" },
        active: [
          { slug: "latest", url: "/en/latest/" },
          { slug: "stable", url: "/en/stable/" },
        ],
      },
    }),
    null
  );

  // Incomplete PR preview current slug with unsafe URL
  assert.equal(
    parseRtdVersions({
      versions: {
        current: { slug: "607", urls: { documentation: "javascript:alert(1)" } },
        active: [{ slug: "latest", url: "/en/latest/" }],
      },
    }),
    null
  );

  // Active entries all invalid / unsafe
  assert.equal(
    parseRtdVersions({
      versions: {
        current: { slug: "bad", url: "/en/bad/" },
        active: [
          { slug: "bad", urls: { documentation: "javascript:alert(1)" } },
          { slug: "", urls: { documentation: "/en/empty/" } },
        ],
      },
    }),
    null
  );
});

test("mountRtdSwitcher and initRtdVersionSwitchers keep flyout untouched on incomplete payloads and handle repeated mounts", () => {
  const { doc, root, select } = makeSwitcherDom();
  const navigated: string[] = [];
  const win: Record<string, unknown> = {};

  initRtdVersionSwitchers(
    doc as unknown as Document,
    win as any,
    (url) => navigated.push(url)
  );

  const apply = win.__upltRtdApplyPayload as (raw: unknown) => boolean;
  assert.equal(typeof apply, "function");

  // Incomplete PR 607 payload (no usable current URL) leaves switcher hidden and ready class unset
  assert.equal(
    apply({
      versions: {
        current: { slug: "607" },
        active: [
          { slug: "latest", url: "/en/latest/" },
          { slug: "stable", url: "/en/stable/" },
        ],
      },
    }),
    false
  );
  assert.equal(root.hidden, true);
  assert.equal(doc.documentElement.classList.contains(RTD_SWITCHER_READY_CLASS), false);

  // Valid PR 607 payload mounts switcher and sets ready class
  const valid607 = {
    versions: {
      current: { slug: "607", urls: { documentation: "/en/607/" } },
      active: [
        { slug: "latest", urls: { documentation: "/en/latest/" } },
        { slug: "stable", urls: { documentation: "/en/stable/" } },
      ],
    },
  };
  assert.equal(apply(valid607), true);
  assert.equal(root.hidden, false);
  assert.equal(select!.value, "/en/607/");
  assert.equal(doc.documentElement.classList.contains(RTD_SWITCHER_READY_CLASS), true);

  // Repeated mount does not duplicate the change listener
  assert.equal(apply(valid607), true);
  assert.equal((select!.listeners["change"] || []).length, 1);

  // Selecting current URL does not navigate; selecting another safe URL navigates once
  select!.value = "/en/607/";
  select!.dispatch("change");
  assert.deepEqual(navigated, []);

  select!.value = "/en/stable/";
  select!.dispatch("change");
  assert.deepEqual(navigated, ["/en/stable/"]);

  // Unsafe URL is ignored
  select!.value = "javascript:alert(1)";
  select!.dispatch("change");
  assert.deepEqual(navigated, ["/en/stable/"]);

  // Empty versions or versions without a current entry fail cleanly
  assert.equal(
    mountRtdSwitcher(root as unknown as HTMLElement, { currentSlug: "x", versions: [] }),
    false
  );
  assert.equal(
    mountRtdSwitcher(root as unknown as HTMLElement, {
      currentSlug: "607",
      versions: [{ slug: "latest", label: "latest", url: "/en/latest/", current: false }],
    }),
    false
  );
});

test("initRtdVersionSwitchers consumes early buffered payload and handles missing roots/select gracefully", () => {
  // No switcher roots in DOM: exits cleanly
  const emptyDoc = new FakeDoc();
  const emptyWin: Record<string, unknown> = {};
  initRtdVersionSwitchers(emptyDoc as unknown as Document, emptyWin as any);
  assert.equal(emptyWin.__upltRtdApplyPayload, undefined);

  // Early buffered payload on window.__upltRtdAddonsPayload mounts immediately
  const { doc, root, select } = makeSwitcherDom();
  const win: Record<string, unknown> = {
    __upltRtdAddonsPayload: {
      versions: {
        current: { slug: "latest", urls: { documentation: "/en/latest/" } },
        active: [
          { slug: "latest", urls: { documentation: "/en/latest/" } },
          { slug: "stable", urls: { documentation: "/en/stable/" } },
        ],
      },
    },
  };
  initRtdVersionSwitchers(doc as unknown as Document, win as any);
  assert.equal(root.hidden, false);
  assert.equal(select!.value, "/en/latest/");
  assert.equal(doc.documentElement.classList.contains(RTD_SWITCHER_READY_CLASS), true);

  // Switcher root missing <select> fails mount and does not set ready class
  const broken = makeSwitcherDom(false);
  const brokenWin: Record<string, unknown> = {
    ReadTheDocsAddons: {
      data: win.__upltRtdAddonsPayload,
    },
  };
  initRtdVersionSwitchers(broken.doc as unknown as Document, brokenWin as any);
  assert.equal(broken.root.hidden, true);
  assert.equal(broken.doc.documentElement.classList.contains(RTD_SWITCHER_READY_CLASS), false);
});
