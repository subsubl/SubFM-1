// SPDX-License-Identifier: GPL-3.0-only
// SubFM-1 self-hosted player glue — the /play/ route.
//
// Owner directive (2026-12-23): "run full image in browser should just be play,
// and not relink to original emulator but our own cloned and credited in our
// look." This module resolves a catalog entry into a SAME-ORIGIN (on the live
// site) package URL and mounts the VENDORED fm1-emu runtime from site/emu/
// inside our synthwave chassis. Nothing here edits vendored files; the adapter
// is entirely ours (see site/emu/VENDORED.md, modifications: NONE).
//
// CONTRACT (re-verified against the vendored deployment at pin
// e8efd2af90113f96818f20a825807b8f816643ed, web/main.js linkedFirmware()):
//   * ?package= MUST be an ABSOLUTE https URL — a relative path, an http://
//     URL, or anything else makes linkedFirmware() return null and their page
//     SILENTLY FALLS BACK to the catalog default firmware. That would make
//     "Play TWOOP" audibly play someone else's synth, so we validate with the
//     SAME rule and fail honestly instead of ever handing them a bad URL.
//   * &name= labels the running firmware in their UI (we pass the catalog
//     display name; their fallback would be the last path segment minus .fwsc).
//   * &embed=1 renders the device-and-controls-only view ([data-embed] in
//     their style.css hides the marketing chrome) — "a window on another
//     site", which is exactly what this chassis is.
//
// SECURITY MODEL: catalog.json is external data; a javascript:/data:/http:
// value must never become a live iframe src here (mirrors site.js safeHref and
// app-page.js safeUrl — except STRICTER, because the vendored runtime itself
// only accepts https). Every dynamic fact is rendered with textContent.
//
// NODE-IMPORTABLE: pure helpers are exported for tests/test_play.mjs; the DOM
// boot is guarded the house way (site.js/app-page.js pattern) so importing
// this module elsewhere stays inert.

/** The vendored runtime's page, relative to a document on the /play/ route.
 *  The route lives ONE LEVEL BELOW the site root (<root>/play/), so the
 *  runtime is reached by going UP one directory: "../emu/index.html".
 *  Regression-pinned by tests/test_play.mjs (first E2E caught the bare
 *  "emu/index.html" form resolving to /play/emu/index.html → 404). */
export const EMU_PAGE_ROOT_RELATIVE = "../emu/index.html";

/** Protocol rule the vendored linkedFirmware() enforces — mirrored exactly. */
export function isAbsoluteHttpsUrl(raw) {
  if (typeof raw !== "string" || !raw) return false;
  try {
    return new URL(raw).protocol === "https:";
  } catch {
    return false;
  }
}

/**
 * Mirror-first package URL for a catalog entry: artifact.urls order already
 * puts the Pages mirror (site/fw/) ahead of the GitHub release asset, and the
 * validator guarantees real https URLs. Returns null when the entry carries no
 * usable https URL — callers must then show an honest error, NEVER boot a
 * guessed package.
 */
export function pickPackageUrl(entry) {
  const urls = Array.isArray(entry?.artifact?.urls) ? entry.artifact.urls : [];
  for (const u of urls) if (isAbsoluteHttpsUrl(u)) return u;
  return isAbsoluteHttpsUrl(entry?.artifact?.url) ? entry.artifact.url : null;
}

/**
 * Resolve ?fw=<id> against a loaded catalog. Kinds:
 *   { ok: true,  entry }                    — playable entry
 *   { ok: false, kind: "opt-out" }          — emulator_fallback === false
 *   { ok: false, kind: "unknown-id" }       — no catalog entry with that id
 *   { ok: false, kind: "no-package-url" }   — entry exists but no https URL
 *   { ok: false, kind: "invalid-catalog" }  — shape check failed
 */
export function resolvePlayTarget(catalog, fwId) {
  if (!catalog || catalog.schema_version !== 1 || !Array.isArray(catalog.firmwares)) {
    return { ok: false, kind: "invalid-catalog" };
  }
  const entry = catalog.firmwares.find((f) => f && f.id === fwId);
  if (!entry) return { ok: false, kind: "unknown-id" };
  if (entry.emulator_fallback === false) return { ok: false, kind: "opt-out" };
  const pkg = pickPackageUrl(entry);
  if (!pkg) return { ok: false, kind: "no-package-url" };
  return { ok: true, entry, pkg };
}

/**
 * Build the vendored runtime's embed src. `pageBase` is the runtime page
 * resolved against the CURRENT document (e.g. "../emu/index.html" from /play/
 * or "../../emu/index.html" from /app/<id>/); the package URL must already be
 * validated (absolute https — their guard). URLSearchParams does the encoding;
 * no string concatenation of raw values.
 */
export function buildEmbedSrc(pageBase, pkgUrl, name) {
  const q = new URLSearchParams({ package: pkgUrl, name: String(name ?? ""), embed: "1" });
  const joiner = pageBase.includes("?") ? "&" : "?";
  return `${pageBase}${joiner}${q.toString()}`;
}

/**
 * Honest feature gate, evaluated BEFORE any multi-MB wasm is fetched. Inputs
 * are injectable for tests; defaults read the live environment.
 *  - webassembly: the emulator core is wasm32 (no asm.js fallback exists).
 *  - secureAudio: their AudioWorklet processor needs a secure context
 *    (https or localhost/127.0.0.1); elsewhere their page refuses audio.
 *  - audioWorklet: constructor presence (proxy signal; the runtime re-checks
 *    and reports its own honest error if the worklet cannot load).
 */
export function playerFeatures(env = globalThis) {
  const webassembly = typeof env.WebAssembly === "object" && env.WebAssembly !== null;
  const secure = Boolean(env.isSecureContext)
    || String(env.location?.hostname ?? "") === "localhost"
    || String(env.location?.hostname ?? "") === "127.0.0.1";
  const audioWorklet = typeof env.AudioWorkletNode === "function"
    && Boolean(env.AudioContext ?? env.webkitAudioContext);
  const reasons = [];
  if (!webassembly) reasons.push("this browser has no WebAssembly, and the emulator core is WebAssembly-only");
  if (!secure) reasons.push("the emulator's audio worklet needs a secure context (HTTPS, or localhost in development)");
  if (!audioWorklet) reasons.push("this browser exposes no WebAudio worklet processor");
  return { webassembly, secure, audioWorklet, ok: reasons.length === 0, reasons };
}

// ---------------------------------------------------------------- boot (DOM)

const $ = (id) => document.getElementById(id);

async function loadCatalogFromDocument() {
  // Same-origin fetch resolved against the DOCUMENT url (house lesson from
  // site.js: import.meta.url here would resolve to js/catalog.json). This
  // module lives in js/ while the page lives at /play/ — both cases covered
  // by anchoring on document.baseURI: ../catalog.json lands at the site root.
  const response = await fetch(new URL("../catalog.json", document.baseURI), { cache: "no-cache" });
  if (!response.ok) throw new Error(`HTTP ${response.status} fetching catalog.json`);
  const catalog = await response.json();
  if (!catalog || catalog.schema_version !== 1 || !Array.isArray(catalog.firmwares)) {
    throw new Error("catalog.json does not look like a SubFM-1 v1 catalog");
  }
  return catalog;
}

function setStatus(text, className = "note") {
  const el = $("play-status");
  if (!el) return;
  el.textContent = text;
  el.className = className;
}

function noteWithLinks(host, text, links) {
  host.textContent = "";
  host.append(document.createTextNode(text + " "));
  for (const [href, label] of links) {
    const a = document.createElement("a");
    a.href = href;
    a.textContent = label;
    host.append(a);
  }
}

function mountPlayer(iframeHost, src, titleText) {
  iframeHost.textContent = "";
  const frame = document.createElement("iframe");
  frame.src = src;
  frame.title = titleText;
  // Same-origin, provenance-proven vendored runtime (site/emu/VENDORED.md).
  // No sandbox attribute: the player legitimately needs its IndexedDB save
  // store, the audio worklet and same-origin scripting; sandboxing would buy
  // nothing against first-party code and would break it. Trust model + the
  // two observed third-party runtime touches (Firmware Hub probe, three.js
  // CDN on the optional 3D toggle) are documented in site/emu/VENDORED.md.
  frame.allow = "autoplay";
  frame.referrerpolicy = "no-referrer";
  frame.className = "play-frame";
  iframeHost.append(frame);
}

async function boot() {
  // Importable-module guard: pure helpers are used by tests and other pages;
  // skip all DOM work when the /play/ elements are absent.
  if (typeof document === "undefined" || !$("play-main")) return;

  const features = playerFeatures();
  if (!features.ok) {
    $("play-well").hidden = true;
    setStatus(features.reasons.join("; ") + ".", "note error");
    noteWithLinks($("play-fallback-note"), "Playback is not possible in this browser.", [
      ["../flasher/", "install to real hardware with the web flasher"],
      ["../", "browse the hub"],
    ]);
    return;
  }

  const params = new URLSearchParams(location.search);
  const fw = params.get("fw");
  let pkg = null;
  let name = "";
  let versionChip = "";

  try {
    if (params.get("package")) {
      // Compat path: an explicit ?package= deep link (older integrations,
      // manual testing). Validated with the runtime's own rule — refuse
      // anything that is not absolute https, with an honest explanation.
      if (!isAbsoluteHttpsUrl(params.get("package"))) {
        throw Object.assign(new Error("invalid-package"), {});
      }
      pkg = params.get("package");
      // Their default label is the last path segment minus .fwsc; we mirror it,
      // decoding safely (a malformed % escape in the query must not throw).
      let last = "";
      try {
        last = decodeURIComponent(pkg.split("/").pop() || "").replace(/\.fwsc$/i, "");
      } catch {
        last = (pkg.split("/").pop() || "").replace(/\.fwsc$/i, "");
      }
      name = params.get("name") || last;
    } else if (fw) {
      setStatus("Resolving the package from catalog.json…", "note");
      const catalog = await loadCatalogFromDocument();
      const result = resolvePlayTarget(catalog, fw);
      if (!result.ok) {
        if (result.kind === "opt-out") {
          $("play-well").hidden = true;
          setStatus(`“${fw}” opted out of browser playback (emulator_fallback: false in its catalog entry).`, "note warn");
          noteWithLinks($("play-fallback-note"), "This app asks you to use the hardware route instead.", [
            ["../flasher/", "the web flasher"],
            ["../catalog.json", "catalog.json"],
          ]);
          return;
        }
        throw Object.assign(new Error(result.kind), { fw });
      }
      pkg = result.pkg;
      name = String(result.entry.name ?? result.entry.id ?? "");
      versionChip = ` v${result.entry.version}${result.entry.channel && result.entry.channel !== "stable" ? ` (${result.entry.channel})` : ""}`;
    } else {
      throw Object.assign(new Error("missing-target"), {});
    }
  } catch (cause) {
    $("play-well").hidden = true;
    const kind = cause && cause.message;
    if (kind === "invalid-package") {
      setStatus("The ?package= deep link is not a valid absolute https URL, so the vendored runtime would silently ignore it (and boot its own default firmware instead — which would be a lie about what you asked to play). Refusing to guess.", "note error");
    } else if (kind === "unknown-id" || kind === "no-package-url") {
      setStatus(kind === "unknown-id"
        ? `The catalog has no entry with id “${cause.fw}”. It may not be published yet, or the link is mistyped.`
        : `The catalog entry “${cause.fw}” lists no usable https package URL, so the player cannot verify what it would run. Refusing to guess.`, "note error");
      noteWithLinks($("play-fallback-note"), "You can:", [
        ["../catalog.json", "read catalog.json"],
        ["../", "browse the hub"],
      ]);
    } else if (kind === "missing-target") {
      setStatus("Nothing to play: this page needs ?fw=<catalog id> (or a ?package= https deep link). Pick an app on the hub and press its play chip.", "note");
      noteWithLinks($("play-fallback-note"), "Start here:", [["../#apps", "the hub's app grid"], ["../catalog.json", "catalog.json"]]);
    } else {
      setStatus(`Could not load the catalog (${cause.message}). It lives at catalog.json next to this page — if you opened the files from disk, serve the site/ directory over HTTP (e.g. python3 -m http.server) instead.`, "note error");
    }
    return;
  }

  // Success: retitle, fill the credit line's app slot, mount the runtime.
  const appName = $("play-app-name");
  if (appName) appName.textContent = `${name}${versionChip}`;
  document.title = `Play ${name} in the browser — SubFM-1`;
  const pageBase = new URL(EMU_PAGE_ROOT_RELATIVE, document.baseURI).href;
  // CLS discipline (measured + fixed 2026-12-23): PRESERVE the status row's
  // box instead of collapsing it. visibility keeps the "Resolving…" text
  // laid out — invisible and out of the accessibility tree — so the mount
  // causes zero layout shift; the reserved exhibit box (.play-reserve,
  // geometry-identical to the frame) absorbs the iframe's arrival. The old
  // hidden=true collapsed the row and shifted everything below it.
  $("play-status").style.visibility = "hidden";
  $("play-well").hidden = false;
  mountPlayer($("play-well"), buildEmbedSrc(pageBase, pkg, name),
    `SubFM-1 self-hosted player running ${name} (vendored fm1-emu runtime)`);
}

boot();
