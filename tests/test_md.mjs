// SPDX-License-Identifier: GPL-3.0-only
// Unit tests for web/shared/md-core.mjs — the hand-rolled sanitising markdown renderer
// used by the app-detail "Play settings / docs" panels. Run with:
//   node --test tests/*.test.mjs        (or: node --test tests/test_md.mjs)
//
// These tests double as a security regression suite: the renderer feeds
// innerHTML on hub pages, so every injection vector below must stay neutralised.

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
// Module moved to web/shared/md-core.mjs in the Nuxt 4 migration (site/js/
// retired with the hand-made hub); assertions below are UNCHANGED.
import { renderMarkdown, safeUrl, toGithubBrowse } from "../web/shared/md-core.mjs";

const RAW_BASE = "https://raw.githubusercontent.com/subsubl/SubFM-1/twoop-v0.1/apps/twoop/README.md";

test("plain paragraphs and ATX headings render", () => {
  const html = renderMarkdown("# Title\n\nSome **bold** text.\n");
  assert.match(html, /<h2>Title<\/h2>/); // h1 in docs maps to h2 on the page
  assert.match(html, /<p>Some <strong>bold<\/strong> text\.<\/p>/);
});

test("pipe tables render with head/body", () => {
  const html = renderMarkdown("| A | B |\n| --- | --- |\n| 1 | 2 |\n");
  assert.match(html, /<table><thead><tr><th>A<\/th><th>B<\/th>/);
  assert.match(html, /<tbody><tr><td>1<\/td><td>2<\/td>/);
});

test("unordered and ordered lists render", () => {
  const ul = renderMarkdown("- one\n- two\n");
  assert.match(ul, /<ul><li>one<\/li><li>two<\/li><\/ul>/);
  const ol = renderMarkdown("1. first\n2. second\n");
  assert.match(ol, /<ol><li>first<\/li><li>second<\/li><\/ol>/);
});

test("fenced and indented code blocks stay escaped", () => {
  const fenced = renderMarkdown("```\n<script>alert(1)</script>\n```\n");
  assert.ok(!/<script/i.test(fenced), "raw script must not survive");
  assert.match(fenced, /&lt;script&gt;/);
  const indented = renderMarkdown("    <img src=x onerror=alert(1)>\n");
  assert.ok(!/<img/i.test(indented), "raw img must not survive");
  assert.match(indented, /&lt;img/);
});

test("inline code, bold, italic", () => {
  const html = renderMarkdown("Use `fm1_install.py`, **carefully**, *gently*.\n");
  assert.match(html, /<code>fm1_install\.py<\/code>/);
  assert.match(html, /<strong>carefully<\/strong>/);
  assert.match(html, /<em>gently<\/em>/);
});

test("raw HTML in source is escaped, never parsed", () => {
  const html = renderMarkdown('<div onclick="evil()">hi</div>\n<img src=x onerror=alert(1)>');
  // Safety property: every raw "<tag" in the output must be one the RENDERER
  // itself emits. Escaped text may still contain sequences like "onclick=" or
  // "&lt;div" — inert text. Scan all tags and check them against an allow-list.
  const ALLOWED = new Set(["p", "h2", "h3", "ul", "ol", "li", "table", "thead", "tbody",
    "tr", "th", "td", "pre", "code", "blockquote", "hr", "a", "img", "strong", "em"]);
  const found = [...html.matchAll(/<\/?([a-zA-Z][a-zA-Z0-9]*)/g)].map((m) => m[1].toLowerCase());
  const leaked = found.filter((t) => !ALLOWED.has(t));
  assert.deepEqual(leaked, [], `renderer emitted a non-allow-listed tag: ${leaked.join(",")}`);
  assert.ok(!found.includes("div") && !found.includes("script"), "source element survived");
  assert.match(html, /&lt;div/);
  assert.match(html, /&lt;img/);
});

test("javascript: and data: URLs are refused", () => {
  assert.equal(safeUrl("javascript:alert(1)", RAW_BASE), null);
  assert.equal(safeUrl("JaVaScRiPt:alert(1)", RAW_BASE), null);
  assert.equal(safeUrl("data:text/html,<script>", RAW_BASE), null);
  assert.equal(safeUrl("vbscript:x", RAW_BASE), null);
  const html = renderMarkdown("[click](javascript:alert(1))\n");
  assert.ok(!/href=/i.test(html), "unsafe href leaked into markup");
  assert.match(html, /\[click\]\(javascript:alert\(1\)\)/, "unsafe link stays literal text");
  // mailto is allowed
  assert.match(safeUrl("mailto:someone@example.com", RAW_BASE) ?? "", /^mailto:/);
});

test("http(s) links get rel/target; relative links resolve against baseUrl", () => {
  const html = renderMarkdown("[ext](https://example.com/a) and [rel](./docs/X.md)\n", { baseUrl: RAW_BASE });
  assert.match(html, /<a href="https:\/\/example\.com\/a" rel="noopener noreferrer" target="_blank">ext<\/a>/);
  // Relative resolves against baseUrl, then raw.githubusercontent URLs are
  // rewritten to browsable github.com/blob URLs (toGithubBrowse contract).
  assert.match(html, /href="https:\/\/github\.com\/subsubl\/SubFM-1\/blob\/twoop-v0\.1\/apps\/twoop\/docs\/X\.md"/);
});

test("raw.githubusercontent links are rewritten to github.com blob/tree", () => {
  assert.equal(
    toGithubBrowse("https://raw.githubusercontent.com/o/r/ref/docs/A.md"),
    "https://github.com/o/r/blob/ref/docs/A.md",
  );
  assert.equal(
    toGithubBrowse("https://raw.githubusercontent.com/o/r/ref/somedir"),
    "https://github.com/o/r/tree/ref/somedir",
  );
  assert.equal(toGithubBrowse("https://example.com/x"), "https://example.com/x");
});

test("images render with resolved, browsable src", () => {
  const html = renderMarkdown("![alt text](screen.png)\n", { baseUrl: RAW_BASE });
  assert.match(html, /<img src="https:\/\/github\.com\/subsubl\/SubFM-1\/blob\/twoop-v0\.1\/apps\/twoop\/screen\.png" alt="alt text" loading="lazy">/);
  const unsafe = renderMarkdown("![x](javascript:alert(1))\n");
  assert.ok(!/<img/i.test(unsafe));
});

test("blockquotes and horizontal rules", () => {
  const html = renderMarkdown("> quoted **text**\n\n---\n");
  assert.match(html, /<blockquote><p>quoted <strong>text<\/strong><\/p><\/blockquote>/);
  assert.match(html, /<hr>/);
});

test("non-string input yields empty string, not a crash", () => {
  assert.equal(renderMarkdown(null), "");
  assert.equal(renderMarkdown(undefined), "");
  assert.equal(renderMarkdown(42), "");
});

test("the real apps/twoop/README.md renders clean and complete", () => {
  let src;
  try {
    src = readFileSync(new URL("../apps/twoop/README.md", import.meta.url), "utf8");
  } catch {
    return; // repo layout without apps/ (e.g. running from site only) — skip
  }
  const html = renderMarkdown(src, { baseUrl: RAW_BASE });
  assert.ok(html.length > 1000, "expected substantial output");
  assert.match(html, /<h2>TWOOP<\/h2>/);
  assert.match(html, /FM-1_65x/, "identity family from the README survives");
  assert.match(html, /<table>/, "controls table rendered");
  assert.ok(!/<script/i.test(html));
  assert.ok(!/javascript:/i.test(html));
  assert.ok(!/<[^>]*\son\w+\s*=/i.test(html), "no event-handler attribute inside any real tag");
  // relative doc links became browsable github.com URLs
  assert.match(html, /https:\/\/github\.com\/subsubl\/SubFM-1\/blob\/twoop-v0\.1\/docs\/IDENTITIES\.md/);
});