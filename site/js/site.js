// SubFM-1 hub renderer — vanilla ES module, no dependencies, no build step.
// Renders the app-card grid from catalog.json (SPEC §6/§8), builds client-side
// tag filters, and feature-detects Web MIDI for the Flash & Backup panel.
//
// Rules honoured here:
//  * every catalog value reaches the DOM via textContent/createElement — the
//    catalog is external data and must never be parsed as markup;
//  * a failed fetch degrades to a clear message, never a blank grid (AC-16);
//  * an empty catalog says so honestly instead of pretending (the seed state);
//  * Install deep-links into the vendored flasher as flasher/?fw=<id>.

const $ = (id) => document.getElementById(id);

const CHANNEL_RANK = { stable: 0, beta: 1, dev: 2 };

// Self-hosted Tier-2 player (owner directive 2026-12-23): "run full image in
// browser should just be play, and not relink to original emulator but our own
// cloned and credited in our look." The player runtime is fm1-emu (MIT,
// © 2026 Joakim Eriksson), VENDORED byte-for-byte at site/emu/ from upstream's
// CI build of commit e8efd2af90113f96818f20a825807b8f816643ed — provenance
// proofs, inventory and the zero-modification record: site/emu/VENDORED.md;
// licence text: site/emu/LICENSE. Cards link into OUR /play/ chassis route,
// which resolves the catalog entry and mounts the vendored runtime
// same-origin (its ?package=&name=&embed=1 contract re-verified at that pin:
// absolute https package URL, name label, device-only embed view). The old
// external deep-link pattern (joakimeriksson.github.io/fm1-emu/?package=…) is
// retired; attribution to upstream stays visible on every surface that plays.
const PLAY_ROUTE = "play/";

/** Self-hosted player deep link for `entry`; null when it has no id.
 *  `prefix` adapts the relative depth ("../../" from /app/<id>/ pages). */
export function selfHostedPlayUrl(entry, prefix = "") {
  const id = String(entry?.id ?? "");
  if (!id) return null;
  return `${prefix}${PLAY_ROUTE}?fw=${encodeURIComponent(id)}`;
}

async function loadCatalog() {
  // Same-origin fetch, resolved against the DOCUMENT url (this module lives in
  // js/ while catalog.json sits at the site root — a bug found by live render
  // testing on 2026-12-23: import.meta.url here would resolve to js/catalog.json).
  const response = await fetch(new URL("catalog.json", document.baseURI), { cache: "no-cache" });
  if (!response.ok) throw new Error(`HTTP ${response.status} fetching catalog.json`);
  const catalog = await response.json();
  if (!catalog || catalog.schema_version !== 1 || !Array.isArray(catalog.firmwares)) {
    throw new Error("catalog.json does not look like a SubFM-1 v1 catalog");
  }
  return catalog;
}

// ---------------------------------------------------------------- card grid

function badge(text, className) {
  const span = document.createElement("span");
  span.className = `badge${className ? ` ${className}` : ""}`;
  span.textContent = text;
  return span;
}

/** Graceful placeholder art when a catalog entry has no screenshots (M3):
 *  the hub logo mark on a subtle panel — never a hole, never fabricated art. */
function artFallback(name) {
  const box = document.createElement("div");
  box.className = "shot shot-fallback";
  box.setAttribute("role", "img");
  box.setAttribute("aria-label", `${name}: no screenshot published yet`);
  const img = document.createElement("img");
  img.src = "img/logo.svg";
  img.alt = "";
  img.width = 64;
  img.height = 64;
  img.loading = "lazy";
  box.append(img);
  return box;
}

/** Only https (absolute) or relative-same-site URLs may reach href/src —
 *  catalog.json is external data; a javascript: or http:// value must never
 *  become a live link here (mirrors app-page.js safeUrl). */
function safeHref(raw) {
  if (typeof raw !== "string" || !raw) return null;
  try {
    const u = new URL(raw, document.baseURI);
    if (u.protocol === "https:" || u.origin === location.origin) return u.href;
    return null;
  } catch {
    return null;
  }
}

function cardFor(entry) {
  const card = document.createElement("article");
  card.className = "card";
  card.dataset.tags = (entry.tags || []).join(" ");

  const heading = document.createElement("h3");
  heading.textContent = entry.name;
  const version = document.createElement("span");
  version.className = "version";
  version.textContent = `v${entry.version}`;
  heading.append(" ", version);
  card.append(heading);

  const badges = document.createElement("div");
  badges.className = "badges";
  badges.append(badge(entry.license, "license"));
  if (entry.channel && entry.channel !== "stable") badges.append(badge(entry.channel, `channel-${entry.channel}`));
  for (const tag of entry.tags || []) badges.append(badge(tag));
  card.append(badges);

  // Card art (M3): prefer catalog `screenshots[0]` (emitter-populated), then
  // the legacy `screenshot` field; when neither exists, fall back to the hub
  // logo mark instead of leaving a hole or a broken-image icon. The emitter
  // (tools/make_catalog.py, Daedalus) should populate `screenshots[]` from the
  // release's *-screen-*.png assets — until it does, every card gets graceful
  // fallback art. App-detail pages additionally hot-link release assets live.
  const shots = Array.isArray(entry.screenshots) ? entry.screenshots.map(safeHref).filter(Boolean) : [];
  const shotUrl = shots[0] || safeHref(entry.screenshot);
  if (shotUrl) {
    const img = document.createElement("img");
    img.className = "shot";
    img.loading = "lazy";
    img.alt = `Screenshot of ${entry.name} running on the hardware`;
    img.src = shotUrl;
    // A missing host-test PNG must not leave a broken-image icon (AC-18 honesty):
    // swap in the same fallback art the empty state uses.
    img.addEventListener("error", () => {
      img.replaceWith(artFallback(entry.name));
    }, { once: true });
    card.append(img);
  } else {
    card.append(artFallback(entry.name));
  }

  const desc = document.createElement("p");
  desc.className = "desc";
  desc.textContent = entry.description || "";
  card.append(desc);

  const meta = document.createElement("p");
  meta.className = "meta";
  const sha = entry.artifact && entry.artifact.sha256 ? String(entry.artifact.sha256) : "";
  const size = entry.artifact && entry.artifact.size_bytes ? `${Math.max(1, Math.round(entry.artifact.size_bytes / 1024))} KiB` : "";
  meta.textContent = [entry.author, size, sha ? `sha256 ${sha.slice(0, 8)}…` : ""]
    .filter(Boolean).join(" · ");
  if (sha) meta.title = `Full SHA-256: ${sha}\nThe flasher verifies this hash before anything is written.`;
  card.append(meta);

  const actions = document.createElement("div");
  actions.className = "actions";
  const install = document.createElement("a");
  install.className = "install";
  install.href = `flasher/?fw=${encodeURIComponent(entry.id)}`;
  install.textContent = "Install";
  install.setAttribute("aria-label", `Install ${entry.name} ${entry.version} with the web flasher`);
  actions.append(install);
  // ▶ Play in browser (Tier 1): the catalog's own playable link. play_url wins when
  // both are present (it is the explicit “direct browser-playable” field); sim_url
  // (our CI-built WASM sim, landing later) is the fallback. Absent ⇒ no affordance.
  const playUrl = safeHref(
    (typeof entry.play_url === "string" && entry.play_url)
    || (typeof entry.sim_url === "string" && entry.sim_url)
    || null);
  if (playUrl) {
    const play = document.createElement("a");
    play.className = "play";
    play.href = playUrl;
    play.rel = "noopener";
    play.target = "_blank";
    play.textContent = "▶ Play in browser";
    play.setAttribute("aria-label", `Play ${entry.name} ${entry.version} in the browser (opens a new tab)`);
    actions.append(play);
  }
  // Tier 2: run the FULL firmware image through OUR self-hosted player
  // (/play/, vendored fm1-emu runtime — MIT © Joakim Eriksson; see
  // site/emu/VENDORED.md). Owner directive 2026-12-23: it "should just be
  // play", not a relink to the upstream emulator's domain. Honours the
  // catalog's optional emulator_fallback flag (default true). Label rule:
  // plain "▶ Play in browser" while no Tier-1 sim chip exists (today);
  // once play_url/sim_url entries land, this becomes "▶ Play full image"
  // so the two chips never read identically.
  if (entry.emulator_fallback !== false) {
    const play = selfHostedPlayUrl(entry);
    if (play) {
      const run = document.createElement("a");
      run.className = "emu";
      run.href = play;
      const solo = !playUrl;
      run.textContent = solo ? "▶ Play in browser" : "▶ Play full image";
      run.title = solo
        ? `Plays ${entry.name}'s actual .fwsc image in SubFM-1's self-hosted browser player (vendored fm1-emu runtime, MIT © Joakim Eriksson) — no hardware needed.`
        : `Plays the full .fwsc image (as opposed to the per-app sim above) in SubFM-1's self-hosted browser player.`;
      run.setAttribute("aria-label", solo
        ? `Play in browser — ${entry.name} ${entry.version} (full firmware image)`
        : `Play full image — ${entry.name} firmware (SubFM-1 self-hosted player)`);
      actions.append(run);
    }
  }
  if (entry.source) {
    const srcHref = safeHref(entry.source);
    if (srcHref) {
      const source = document.createElement("a");
      source.className = "source";
      source.href = srcHref;
      source.rel = "noopener noreferrer";
      source.target = "_blank";
      source.textContent = "Source";
      actions.append(source);
    }
  }
  // Details: link the catalog's own homepage field when present (the
  // app-detail page on the deployed hub), so every published app has a path
  // to its full page. safeHref() already enforces https for absolute URLs.
  const detailsHref = safeHref(entry.homepage);
  if (detailsHref) {
    const details = document.createElement("a");
    details.className = "source details";
    details.href = detailsHref;
    details.rel = "noopener noreferrer";
    details.target = "_blank";
    details.textContent = "Details →";
    details.setAttribute("aria-label", `Full details for ${entry.name} ${entry.version}`);
    actions.append(details);
  }
  card.append(actions);
  return card;
}

function renderGrid(catalog) {
  const grid = $("app-grid");
  const status = $("catalog-status");
  grid.replaceChildren();

  const entries = [...catalog.firmwares].sort((a, b) =>
    (CHANNEL_RANK[a.channel] ?? 1) - (CHANNEL_RANK[b.channel] ?? 1)
    || String(a.name).localeCompare(String(b.name)));

  if (!entries.length) {
    status.textContent = "The catalog is empty: no app releases have been published yet. "
      + "Entries appear here automatically once CI publishes a tagged release — nothing is hand-listed.";
    status.className = "note";
    return;
  }

  status.textContent = `${entries.length} app${entries.length === 1 ? "" : "s"} in the catalog`
    + (catalog.updated ? ` · updated ${catalog.updated}` : "");
  status.className = "note";

  const cards = entries.map(cardFor);
  grid.append(...cards);
  buildFilters(cards);
}

// ---------------------------------------------------------------- tag filters

function buildFilters(cards) {
  const box = $("tag-filters");
  const tags = [...new Set(cards.flatMap((c) => (c.dataset.tags || "").split(" ").filter(Boolean)))].sort();
  box.replaceChildren();
  if (tags.length < 1) { box.hidden = true; return; }

  const selected = new Set();
  const apply = () => {
    for (const card of cards) {
      const cardTags = (card.dataset.tags || "").split(" ").filter(Boolean);
      const show = selected.size === 0 || cardTags.some((t) => selected.has(t));
      card.hidden = !show;
    }
  };

  for (const tag of tags) {
    const button = document.createElement("button");
    button.type = "button";
    button.textContent = tag;
    button.setAttribute("aria-pressed", "false");
    button.addEventListener("click", () => {
      if (selected.has(tag)) selected.delete(tag); else selected.add(tag);
      button.setAttribute("aria-pressed", String(selected.has(tag)));
      apply();
    });
    box.append(button);
  }
  box.hidden = false;
}

// ---------------------------------------------------------------- Web MIDI note

function detectWebMidi() {
  const note = $("midi-note");
  const hasMidi = typeof navigator !== "undefined" && "requestMIDIAccess" in navigator;
  const secure = typeof window !== "undefined" ? window.isSecureContext : true;
  if (!hasMidi) {
    note.textContent = "This browser has no Web MIDI (navigator.requestMIDIAccess is missing). "
      + "The web flasher needs a Chromium-based desktop browser — Chrome, Edge, Brave or Opera class — "
      + "on Windows, macOS or Linux over HTTPS. Use the desktop fallbacks instead: tools/fm1_install.py "
      + "from the repository, or M-Flasher on a computer (see the Rescue guide).";
    note.className = "note warn";
  } else if (!secure) {
    note.textContent = "Web MIDI is available, but this page is not a secure context (HTTPS or localhost "
      + "is required). Browsers will refuse MIDI access here — open the hub over HTTPS.";
    note.className = "note warn";
  } else {
    note.textContent = "This browser supports Web MIDI: the flasher can reach a unit over USB MIDI "
      + "once you connect it and grant access.";
    note.className = "note ok";
  }
}

// ---------------------------------------------------------------- boot

async function boot() {
  // Importable-module guard: other pages (e.g. /app/<id>/) may import
  // selfHostedPlayUrl() from here; skip all DOM work when the landing-page
  // elements are absent.
  if (!document.getElementById("app-grid") || !document.getElementById("catalog-status")) return;
  detectWebMidi();
  try {
    const catalog = await loadCatalog();
    renderGrid(catalog);
  } catch (cause) {
    const status = $("catalog-status");
    status.textContent = `Could not load the catalog (${cause.message}). It lives at `
      + "catalog.json next to this page — if you opened the files from disk, serve the site/ "
      + "directory over HTTP (e.g. python3 -m http.server) instead.";
    status.className = "note error";
  }
}

boot();