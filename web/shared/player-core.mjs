// SPDX-License-Identifier: GPL-3.0-only
// Player core — FRAMEWORK-FREE pure helpers for the /play/ chassis.
//
// Why this file exists separately from app/composables/usePlayer.ts: the
// hub's security-regression suite (tests/test_play.mjs) must run under bare
// `node --test` with no build step (house rule: the vendored flasher's tests
// run the same way). Pure logic therefore lives here as plain ESM JS; the
// Nuxt composable is a thin re-export surface. NOTHING in this file may ever
// import Vue/Nuxt/DOM globals.
//
// CONTRACT (re-verified against the vendored fm1-emu deployment at pin
// e8efd2af, web/main.js linkedFirmware()):
//   * ?package= MUST be an ABSOLUTE https URL — anything else makes their
//     loader SILENTLY fall back to the catalog default firmware. We validate
//     with the SAME rule and fail honestly instead of ever handing them a
//     bad URL (which would audibly play someone else's synth).
//   * &name= labels the running firmware in their UI.
//   * &embed=1 renders the device-and-controls-only view ([data-embed] in
//     their style.css hides marketing chrome) — "a window on another site",
//     which is exactly what our chassis is.
//
// SECURITY MODEL: catalog.json is external data; a javascript:/data:/http:
// value must never become a live iframe src. Callers render every dynamic
// fact as text (Vue interpolation escapes by default).

/** Protocol rule the vendored linkedFirmware() enforces — mirrored exactly. */
export function isAbsoluteHttpsUrl(raw) {
  if (typeof raw !== 'string' || !raw) return false
  try {
    return new URL(raw).protocol === 'https:'
  } catch {
    return false
  }
}

/** Mirror-first package URL: artifact.urls order puts the Pages mirror ahead
 *  of the GitHub release asset. Null => callers show an honest error, NEVER
 *  boot a guessed package. */
export function pickPackageUrl(entry) {
  const urls = Array.isArray(entry?.artifact?.urls) ? entry.artifact.urls : []
  for (const u of urls) if (isAbsoluteHttpsUrl(u)) return u
  return isAbsoluteHttpsUrl(entry?.artifact?.url) ? entry.artifact.url : null
}

/**
 * Resolve ?fw=<id> against a loaded catalog. Kinds:
 *   { ok: true,  entry, pkg }                 — playable entry
 *   { ok: false, kind: "opt-out" }            — emulator_fallback === false
 *   { ok: false, kind: "unknown-id" }         — no catalog entry with that id
 *   { ok: false, kind: "no-package-url" }     — entry exists but no https URL
 *   { ok: false, kind: "invalid-catalog" }    — shape check failed
 *   { ok: false, kind: "missing-fw" }         — no ?fw= given (picker state)
 */
export function resolvePlayTarget(catalog, fwId) {
  if (!catalog || catalog.schema_version !== 1 || !Array.isArray(catalog.firmwares)) {
    return { ok: false, kind: 'invalid-catalog' }
  }
  if (!fwId) return { ok: false, kind: 'missing-fw' }
  const entry = catalog.firmwares.find((f) => f && f.id === fwId)
  if (!entry) return { ok: false, kind: 'unknown-id' }
  if (entry.emulator_fallback === false) return { ok: false, kind: 'opt-out' }
  const pkg = pickPackageUrl(entry)
  if (!pkg) return { ok: false, kind: 'no-package-url' }
  return { ok: true, entry, pkg }
}

/**
 * Build the vendored runtime's embed src. `pageBase` is the runtime page
 * resolved against the PROJECT-PATH base (e.g. "/SubFM-1/emu/index.html");
 * the package URL must already be validated (absolute https — their guard).
 * URLSearchParams does the encoding; no string concatenation of raw values.
 */
export function buildEmbedSrc(pageBase, pkgUrl, name) {
  const q = new URLSearchParams({ package: pkgUrl, name: String(name ?? ''), embed: '1' })
  const joiner = pageBase.includes('?') ? '&' : '?'
  return `${pageBase}${joiner}${q.toString()}`
}

/**
 * The vendored runtime page under a project-path base. Regression pin
 * (carried from tests/test_play.mjs): the document lives at <root>/play/,
 * the runtime at <root>/emu/index.html — resolving the bare "emu/index.html"
 * against the DOCUMENT produced /play/emu/index.html → 404. The base here is
 * always root-absolute (runtimeConfig.app.baseURL), so the mistake cannot
 * recur by construction; this helper keeps the resolution in ONE place.
 */
export function resolveEmuPageBase(appBaseUrl) {
  const base = String(appBaseUrl || '/').replace(/\/?$/, '/')
  return `${base}emu/index.html`
}

/**
 * Honest feature gate, evaluated BEFORE any multi-MB wasm is fetched.
 * Inputs are injectable for tests; defaults read the live environment.
 *  - webassembly: the emulator core is wasm32 (no asm.js fallback exists).
 *  - secureAudio: their AudioWorklet processor needs a secure context
 *    (https or localhost/127.0.0.1); elsewhere their page refuses audio.
 *  - audioWorklet: constructor presence (proxy signal; the runtime re-checks
 *    and reports its own honest error if the worklet cannot load).
 * Env shapes accepted: { hostname } (new) or { location: { hostname } } (the
 * original suite's shape) — both count localhost/127.0.0.1 as secure.
 */
export function playerFeatures(env = globalThis) {
  const webassembly = typeof env.WebAssembly === 'object' && env.WebAssembly !== null
  const host = env.hostname ?? env.location?.hostname ?? ''
  const secure = Boolean(env.isSecureContext) || host === 'localhost' || host === '127.0.0.1'
  const audioWorklet = typeof env.AudioWorkletNode === 'function'
    && Boolean(env.AudioContext ?? env.webkitAudioContext)
  const reasons = []
  if (!webassembly) reasons.push('this browser has no WebAssembly, and the emulator core is WebAssembly-only')
  if (!secure) reasons.push('the emulator’s audio needs a secure context (HTTPS, or localhost in development)')
  if (!audioWorklet) reasons.push('this browser exposes no WebAudio worklet processor')
  return { webassembly, secure, audioWorklet, ok: reasons.length === 0, reasons }
}

/**
 * Busy-chrome containment predicate (owner law #8: "No busy sign on live
 * performance instruments is allowed"). True when a #status string is the
 * vendored fm1-emu runtime's per-second telemetry readout — its exact format
 * at the pinned commit e8efd2af (site/emu/main.js, frame-message handler):
 *
 *   "<fw name> · <mhz> MHz · <speed>x real time · load <n>% · <t> s"
 *
 * Both markers ('· load', 'real time') appear together in every telemetry
 * rewrite; boot-phase strings ("click Start to boot", "starting audio…",
 * "booting …") and plain error strings never carry either, so only the
 * ticking system-monitor line matches. Pure + framework-free by house rule
 * (tests/test_play.mjs runs this module under bare node --test). The page
 * glue toggles one class on #status when this holds; see pages/play.vue.
 */
export function isTelemetryReadout(text) {
  return typeof text === 'string' && (text.includes('· load') || text.includes('real time'))
}
