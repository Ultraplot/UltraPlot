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

test("isSafeVersionUrl accepts relative and http(s) URLs and rejects unsafe schemes", () => {
  assert.equal(isSafeVersionUrl("/en/latest/"), true);
  assert.equal(isSafeVersionUrl("https://ultraplot.readthedocs.io/en/stable/"), true);
  assert.equal(isSafeVersionUrl("http://localhost:4321/en/preview/"), true);
  assert.equal(isSafeVersionUrl("//evil.example/en/latest/"), false);
  assert.equal(isSafeVersionUrl("javascript:alert(1)"), false);
  assert.equal(isSafeVersionUrl("data:text/html,hi"), false);
  assert.equal(isSafeVersionUrl(""), false);
  assert.equal(isSafeVersionUrl(null), false);
});

test("extractRtdPayload handles CustomEvent detail.data(), detail.data, detail, and raw objects", () => {
  const sample = { versions: { active: [] } };
  assert.deepEqual(extractRtdPayload({ detail: { data: () => sample } }), sample);
  assert.deepEqual(extractRtdPayload({ detail: { data: sample } }), sample);
  assert.deepEqual(extractRtdPayload({ detail: sample }), sample);
  assert.deepEqual(extractRtdPayload(sample), sample);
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
  assert.equal(extractRtdPayload(null), null);
});

test("parseRtdVersions parses standard latest payload", () => {
  const parsed = parseRtdVersions({
    detail: {
      data: () => ({
        versions: {
          current: {
            slug: "latest",
            urls: { documentation: "https://ultraplot.readthedocs.io/en/latest/" },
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
      }),
    },
  });
  assert.ok(parsed);
  assert.equal(parsed.currentSlug, "latest");
  assert.equal(parsed.versions.length, 2);
  assert.deepEqual(
    parsed.versions.map((v) => [v.slug, v.current, v.url]),
    [
      ["latest", true, "https://ultraplot.readthedocs.io/en/latest/"],
      ["stable", false, "https://ultraplot.readthedocs.io/en/stable/"],
    ]
  );
});

test("parseRtdVersions prepends PR preview current slug absent from versions.active", () => {
  const parsed = parseRtdVersions({
    versions: {
      current: {
        slug: "607",
        urls: { documentation: "https://ultraplot--607.org.readthedocs.build/en/607/" },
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
    parsed.versions.map((v) => [v.slug, v.current]),
    [
      ["607", true],
      ["latest", false],
      ["stable", false],
    ]
  );
});

test("parseRtdVersions rejects empty, malformed, and unsafe payloads", () => {
  assert.equal(parseRtdVersions(null), null);
  assert.equal(parseRtdVersions({}), null);
  assert.equal(parseRtdVersions({ versions: { active: [] } }), null);
  assert.equal(
    parseRtdVersions({
      versions: {
        active: [
          { slug: "bad", urls: { documentation: "javascript:alert(1)" } },
          { slug: "", urls: { documentation: "/en/empty/" } },
        ],
      },
    }),
    null
  );
});

test("mountRtdSwitcher and initRtdVersionSwitchers use single callback and gate ready class", () => {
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

  const doc = new FakeDoc();
  const root = new FakeEl("div", doc);
  root.hidden = true;
  const select = new FakeEl("select", doc);
  root.appendChild(select);
  doc.roots.push(root);

  const navigated: string[] = [];
  const win: Record<string, unknown> = {};
  initRtdVersionSwitchers(
    doc as unknown as Document,
    win as any,
    (url) => navigated.push(url)
  );

  const apply = win.__upltRtdApplyPayload as (raw: unknown) => boolean;
  assert.equal(typeof apply, "function");

  // Malformed payload leaves switcher hidden and ready class unset
  assert.equal(apply({ versions: { active: [] } }), false);
  assert.equal(root.hidden, true);
  assert.equal(doc.documentElement.classList.contains(RTD_SWITCHER_READY_CLASS), false);

  // Valid PR 607 payload mounts switcher and sets ready class
  assert.equal(
    apply({
      versions: {
        current: { slug: "607", urls: { documentation: "/en/607/" } },
        active: [
          { slug: "latest", urls: { documentation: "/en/latest/" } },
          { slug: "stable", urls: { documentation: "/en/stable/" } },
        ],
      },
    }),
    true
  );
  assert.equal(root.hidden, false);
  assert.equal(select.value, "/en/607/");
  assert.deepEqual(
    select.children.map((o) => [o.textContent, o.value, o.selected]),
    [
      ["607", "/en/607/", true],
      ["latest", "/en/latest/", false],
      ["stable", "/en/stable/", false],
    ]
  );
  assert.equal(doc.documentElement.classList.contains(RTD_SWITCHER_READY_CLASS), true);

  // Selecting current URL does not navigate; selecting another safe URL navigates
  select.value = "/en/607/";
  select.dispatch("change");
  assert.deepEqual(navigated, []);

  select.value = "/en/stable/";
  select.dispatch("change");
  assert.deepEqual(navigated, ["/en/stable/"]);

  // Unsafe URL is ignored
  select.value = "javascript:alert(1)";
  select.dispatch("change");
  assert.deepEqual(navigated, ["/en/stable/"]);

  // Empty versions fails cleanly
  assert.equal(
    mountRtdSwitcher(root as unknown as HTMLElement, { currentSlug: "x", versions: [] }),
    false
  );
});
