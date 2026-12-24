// SPDX-License-Identifier: GPL-3.0-only
// Unit tests for web/shared/player-core.mjs — the /play/ chassis glue that resolves a
// catalog entry into a vendored-fm1-emu embed src. Run with:
//   node --test tests/test_play.mjs
//
// These tests double as a security regression suite: the glue builds an iframe
// src from EXTERNAL data (catalog.json + query params), so every injection
// vector below must stay neutralised, and the https-only rule that mirrors the
// vendored runtime's linkedFirmware() guard must hold (a bad URL makes their
// page silently boot ITS OWN default firmware — playing the wrong synth while
// claiming to play ours).

import { test } from "node:test";
import assert from "node:assert/strict";
import { readFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { dirname, join } from "node:path";
// Module moved to web/shared/player-core.mjs in the Nuxt 4 migration (the
// hand-made site/js/ was retired with it). Every assertion below is carried
// over UNCHANGED except the two runtime-location pins, which now test the
// project-path-aware resolver (resolveEmuPageBase) instead of the old
// document-relative constant. The security property is identical: the vendored
// runtime must be reached at <root>/emu/index.html, never <root>/play/emu/...
import {
  resolveEmuPageBase,
  isAbsoluteHttpsUrl,
  pickPackageUrl,
  resolvePlayTarget,
  buildEmbedSrc,
  playerFeatures,
} from "../web/shared/player-core.mjs";

const REPO_ROOT = join(dirname(fileURLToPath(import.meta.url)), "..");

// ---------------------------------------------------------------- https rule

test("isAbsoluteHttpsUrl accepts only absolute https URLs", () => {
  assert.equal(isAbsoluteHttpsUrl("https://subsubl.github.io/SubFM-1/fw/twoop-0.1.fwsc"), true);
  assert.equal(isAbsoluteHttpsUrl("https://example.invalid/a?b=c#d"), true);
  // the vendored runtime's exact rejection set:
  assert.equal(isAbsoluteHttpsUrl("http://subsubl.github.io/x.fwsc"), false);      // http
  assert.equal(isAbsoluteHttpsUrl("fw/twoop-0.1.fwsc"), false);                     // relative
  assert.equal(isAbsoluteHttpsUrl("/fw/twoop-0.1.fwsc"), false);                    // root-relative
  assert.equal(isAbsoluteHttpsUrl("//subsubl.github.io/x.fwsc"), false);            // protocol-relative
  assert.equal(isAbsoluteHttpsUrl("javascript:alert(1)"), false);                   // XSS vectors
  assert.equal(isAbsoluteHttpsUrl("data:text/html,<script>alert(1)</script>"), false);
  assert.equal(isAbsoluteHttpsUrl("blob:https://x/y"), false);
  assert.equal(isAbsoluteHttpsUrl("file:///etc/passwd"), false);
  assert.equal(isAbsoluteHttpsUrl(""), false);
  assert.equal(isAbsoluteHttpsUrl(null), false);
  assert.equal(isAbsoluteHttpsUrl(undefined), false);
  assert.equal(isAbsoluteHttpsUrl(42), false);
  // WHATWG normalization quirk, tested deliberately: "https:/single-slash"
  // parses to https://single-slash/ — and the vendored runtime's own guard
  // (same new URL() + protocol check) accepts it too. Our rule must MIRROR
  // theirs exactly, quirks included; that consistency is the security property
  // (we never hand them a URL they would silently reject and fall back on).
  assert.equal(isAbsoluteHttpsUrl("https:/single-slash"), true);
});

// ------------------------------------------------------------ mirror-first

test("pickPackageUrl prefers the Pages mirror (urls order) over the release asset", () => {
  const entry = {
    artifact: {
      url: "https://github.com/subsubl/SubFM-1/releases/download/twoop-v0.1/twoop-0.1.fwsc",
      urls: [
        "https://subsubl.github.io/SubFM-1/fw/twoop-0.1.fwsc",
        "https://github.com/subsubl/SubFM-1/releases/download/twoop-v0.1/twoop-0.1.fwsc",
      ],
      sha256: "0".repeat(64),
    },
  };
  assert.equal(pickPackageUrl(entry), "https://subsubl.github.io/SubFM-1/fw/twoop-0.1.fwsc");
});

test("pickPackageUrl skips non-https entries and falls back to artifact.url", () => {
  assert.equal(
    pickPackageUrl({ artifact: { url: "https://ok.invalid/a.fwsc", urls: ["http://bad.invalid/b", "ftp://c"] } }),
    "https://ok.invalid/a.fwsc",
  );
  assert.equal(pickPackageUrl({ artifact: { url: "https://ok.invalid/a.fwsc" } }), "https://ok.invalid/a.fwsc");
  assert.equal(pickPackageUrl({ artifact: { url: "http://insecure.invalid/a.fwsc", urls: [] } }), null);
  assert.equal(pickPackageUrl({ artifact: {} }), null);
  assert.equal(pickPackageUrl({}), null);
  assert.equal(pickPackageUrl(null), null);
});

// --------------------------------------------------------- target resolution

const CATALOG = {
  schema_version: 1,
  firmwares: [
    { id: "good", name: "Good", version: "1.0", artifact: { urls: ["https://m.invalid/g.fwsc"] } },
    { id: "optout", name: "Optout", version: "1.0", emulator_fallback: false, artifact: { urls: ["https://m.invalid/o.fwsc"] } },
    { id: "nourl", name: "No Url", version: "1.0", artifact: { urls: ["http://m.invalid/n.fwsc"] } },
  ],
};

test("resolvePlayTarget resolves a playable entry", () => {
  const r = resolvePlayTarget(CATALOG, "good");
  assert.equal(r.ok, true);
  assert.equal(r.entry.id, "good");
  assert.equal(r.pkg, "https://m.invalid/g.fwsc");
});

test("resolvePlayTarget kinds are honest and distinct", () => {
  assert.deepEqual(resolvePlayTarget(CATALOG, "nope"), { ok: false, kind: "unknown-id" });
  assert.deepEqual(resolvePlayTarget(CATALOG, "optout"), { ok: false, kind: "opt-out" });
  assert.deepEqual(resolvePlayTarget(CATALOG, "nourl"), { ok: false, kind: "no-package-url" });
  assert.deepEqual(resolvePlayTarget(null, "good"), { ok: false, kind: "invalid-catalog" });
  assert.deepEqual(resolvePlayTarget({ schema_version: 2, firmwares: [] }, "good"), { ok: false, kind: "invalid-catalog" });
  assert.deepEqual(resolvePlayTarget({ schema_version: 1, firmwares: "no" }, "good"), { ok: false, kind: "invalid-catalog" });
});

// ------------------------------------------------------------- embed src

test("buildEmbedSrc percent-encodes everything and keeps embed=1", () => {
  const src = buildEmbedSrc("../emu/index.html", "https://m.invalid/a b&c=fw.sc", "Na/me & <tag>");
  assert.ok(src.startsWith("../emu/index.html?"));
  assert.ok(src.includes("embed=1"));
  // raw dangerous characters never survive into the src string:
  assert.ok(!src.includes("<"), "no raw < in src");
  assert.ok(!src.includes(">"), "no raw > in src");
  assert.ok(!src.includes(" "), "no raw spaces in src");
  // round-trips:
  const q = new URLSearchParams(src.split("?")[1]);
  assert.equal(q.get("package"), "https://m.invalid/a b&c=fw.sc");
  assert.equal(q.get("name"), "Na/me & <tag>");
  assert.equal(q.get("embed"), "1");
});

test("buildEmbedSrc handles a pageBase that already carries a query", () => {
  const src = buildEmbedSrc("emu/index.html?v=x", "https://m.invalid/a.fwsc", "A");
  assert.ok(src.startsWith("emu/index.html?v=x&"));
  assert.ok(src.includes("embed=1"));
});

test("module imports cleanly under node (framework-free pure helpers)", () => {
  // import above already proved it; assert the exported resolvers exist:
  assert.equal(typeof resolveEmuPageBase, "function");
});

test("resolveEmuPageBase pins the runtime to the PROJECT-PATH root, not the route", () => {
  // Regression pin carried from the first headless E2E finding: the document
  // lives at <root>/play/, and resolving a document-relative "emu/index.html"
  // there produced /play/emu/index.html → 404. The Nuxt tree resolves against
  // the root-absolute app.baseURL instead, so the mistake cannot recur; these
  // pins lock the resolved shape for both live and local roots.
  assert.equal(resolveEmuPageBase("/SubFM-1/"), "/SubFM-1/emu/index.html");
  // trailing-slash-less bases normalise to the same target:
  assert.equal(resolveEmuPageBase("/SubFM-1"), "/SubFM-1/emu/index.html");
  assert.equal(resolveEmuPageBase(""), "/emu/index.html");
  // …and against a live document base the iframe src lands on the root runtime:
  const docBase = "https://subsubl.github.io/SubFM-1/play/";
  assert.equal(
    new URL(resolveEmuPageBase("/SubFM-1/"), docBase).href,
    "https://subsubl.github.io/SubFM-1/emu/index.html",
  );
});

// ------------------------------------------------------ feature detection

const FULL_ENV = {
  WebAssembly: {},
  isSecureContext: true,
  AudioWorkletNode: function () {},
  AudioContext: function () {},
  location: { hostname: "subsubl.github.io" },
};

test("playerFeatures: full-featured browser passes", () => {
  const f = playerFeatures(FULL_ENV);
  assert.equal(f.ok, true);
  assert.deepEqual(f.reasons, []);
});

test("playerFeatures: missing wasm / insecure context / no worklet each reported", () => {
  const noWasm = playerFeatures({ ...FULL_ENV, WebAssembly: undefined });
  assert.equal(noWasm.ok, false);
  assert.match(noWasm.reasons.join(" "), /WebAssembly/i);

  const insecure = playerFeatures({ ...FULL_ENV, isSecureContext: false, location: { hostname: "example.invalid" } });
  assert.equal(insecure.ok, false);
  assert.match(insecure.reasons.join(" "), /secure context/i);

  const noWorklet = playerFeatures({ ...FULL_ENV, AudioWorkletNode: undefined });
  assert.equal(noWorklet.ok, false);
  assert.match(noWorklet.reasons.join(" "), /worklet/i);

  const bare = playerFeatures({});
  assert.equal(bare.ok, false);
  assert.equal(bare.reasons.length, 3);
});

test("playerFeatures: localhost and 127.0.0.1 count as secure even when flagged insecure", () => {
  for (const host of ["localhost", "127.0.0.1"]) {
    const f = playerFeatures({ ...FULL_ENV, isSecureContext: false, location: { hostname: host } });
    assert.equal(f.secure, true, `${host} should be secure`);
    assert.equal(f.ok, true);
  }
});

// ------------------------------------------- real catalog: same-origin proof

test("with the REAL site/catalog.json, the resolved package is same-origin on the live site", () => {
  const catalog = JSON.parse(readFileSync(join(REPO_ROOT, "site", "catalog.json"), "utf8"));
  const LIVE_ORIGIN = "https://subsubl.github.io";
  for (const entry of catalog.firmwares) {
    const pkg = pickPackageUrl(entry);
    assert.ok(pkg, `${entry.id}: catalog entry must yield a package URL`);
    // structural same-origin truth: on the live origin the resolved mirror URL
    // shares scheme+host with the page (this is what makes the fetch same-origin
    // instead of relying on CORS):
    assert.equal(new URL(pkg).origin, LIVE_ORIGIN,
      `${entry.id}: mirror URL must be same-origin on the live site`);
    // and the embed src survives encoding round-trip with the real values:
    const src = buildEmbedSrc(`${LIVE_ORIGIN}/SubFM-1/emu/index.html`, pkg, entry.name);
    const q = new URLSearchParams(src.slice(src.indexOf("?") + 1));
    assert.equal(q.get("package"), pkg);
    assert.equal(q.get("name"), entry.name);
    assert.equal(q.get("embed"), "1");
  }
  assert.ok(catalog.firmwares.length >= 1, "catalog must be populated for this test to mean anything");
});
