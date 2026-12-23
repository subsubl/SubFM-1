// SPDX-License-Identifier: GPL-3.0-only
// SubFM-1 addition (not part of upstream m-flasher web): SubFM-1 catalog loading,
// mirror-first artifact URL selection, and SHA-256 verification of catalog
// packages BEFORE their bytes are offered to any installer. See VENDORED.md.
//
// Consumption rules implemented here (SPEC §6):
//   * artifact.urls (optional plural mirror list) is tried FIRST, then artifact.url;
//     browsers are often blocked from fetching GitHub release assets cross-origin,
//     so the Pages-hosted mirror usually answers first.
//   * The entry's sha256 is checked against the downloaded bytes. A mismatch is
//     never retried past: every attempted URL is reported, and nothing is returned
//     unless it verifies. All-zeroes/placeholder hashes are refused outright.
//   * SHA-256 via WebCrypto needs a secure context (HTTPS or localhost); its
//     absence is reported as such rather than skipped.

import { sha256Hex } from "./formats.js";

const HASH_RE = /^[0-9a-f]{64}$/i;
const ZERO_HASH_RE = /^0{64}$/i;

/** Loads the SubFM-1 catalog sitting two levels up (site/catalog.json). */
export async function loadCatalog() {
  const response = await fetch(new URL("../../catalog.json", import.meta.url), { cache: "no-cache" });
  if (!response.ok) throw new Error(`HTTP ${response.status} fetching catalog.json`);
  const catalog = await response.json();
  if (!catalog || catalog.schema_version !== 1 || !Array.isArray(catalog.firmwares)) {
    throw new Error("catalog.json is not a SubFM-1 v1 catalog (schema_version/firmwares missing)");
  }
  return catalog.firmwares;
}

export function findEntry(entries, id) {
  return entries.find((e) => e && e.id === id) ?? null;
}

/** Mirror-first, deduplicated URL order for an entry (SPEC §6 consumption rules). */
export function artifactUrls(entry) {
  const artifact = entry?.artifact ?? {};
  const urls = Array.isArray(artifact.urls) ? [...artifact.urls] : [];
  if (typeof artifact.url === "string" && artifact.url) urls.push(artifact.url);
  return [...new Set(urls.filter((u) => typeof u === "string" && u))];
}

/**
 * Fetches `entry`'s package and verifies its SHA-256. Returns the bytes only on
 * a verified match; on any failure throws an Error naming every attempt.
 * `onProgress(message)` optionally reports each step to the UI.
 */
export async function fetchVerifiedBytes(entry, onProgress = () => {}) {
  const name = `${entry?.name ?? entry?.id ?? "?"} ${entry?.version ?? ""}`.trim();
  const want = String(entry?.artifact?.sha256 ?? "").toLowerCase();
  if (!HASH_RE.test(want) || ZERO_HASH_RE.test(want)) {
    throw new Error(`catalog entry for ${name} has no usable SHA-256 (placeholder or malformed) — refusing to install unverified data`);
  }
  const urls = artifactUrls(entry);
  if (!urls.length) throw new Error(`catalog entry for ${name} lists no artifact URL`);

  const failures = [];
  for (const url of urls) {
    try {
      onProgress(`Fetching ${url}…`);
      const response = await fetch(url, { cache: "no-cache" });
      if (!response.ok) {
        failures.push(`${url}: HTTP ${response.status}`);
        continue;
      }
      const bytes = new Uint8Array(await response.arrayBuffer());
      onProgress(`Verifying the SHA-256 of ${bytes.length} bytes…`);
      let got;
      try {
        got = await sha256Hex(bytes);
      } catch {
        throw new Error("SHA-256 verification is unavailable here (WebCrypto needs HTTPS or localhost) — refusing to install unverified data");
      }
      if (got !== want) {
        failures.push(`${url}: SHA-256 mismatch — catalog says ${want}, this download says ${got}`);
        continue;
      }
      onProgress(`SHA-256 verified: ${got}`);
      return { bytes, url };
    } catch (cause) {
      failures.push(`${url}: ${cause?.message ?? cause}`);
    }
  }
  throw new Error(`Could not fetch a SHA-256-verified copy of ${name}. Attempts:\n  ${failures.join("\n  ")}\nNothing was sent to the unit.`);
}