// SPDX-License-Identifier: GPL-3.0-only
// SubFM-1 app-detail page renderer — hub-feature parity, specialised for the
// SubCore ecosystem. Hand-written vanilla ES module; no frameworks, no build
// step, no external JS dependencies. Released under GPL-3.0-only (see root LICENSING.md).
//
// DESIGN CONTRACT (why things look the way they do):
//
//   * Every dynamic fact comes from ONE of:
//       (a) site/catalog.json          — the committed, CI-generated manifest;
//       (b) GitHub at view time        — api.github.com + raw.githubusercontent.com
//           (both send Access-Control-Allow-Origin: *, verified 2026-12-23),
//           cached in localStorage with a 30-min TTL so repeat views stay far
//           under the 60 req/h unauthenticated limit, each fetch independently
//           degradable to an honest "unavailable right now" note;
//       (c) template constants         — repo-level facts cited in comments
//           (e.g. the attestation signer workflow named by
//           .github/workflows/app-release.yml).
//     Nothing per-app is hard-coded. The app id comes from <body data-app-id>
//     or the /app/<id>/ path, so ANY app directory gets a full page by copying
//     site/app/_template/index.html.
//
//   * XSS discipline: catalog/API strings reach the DOM ONLY via
//     textContent/createElement. The single innerHTML insertion point is the
//     sanitized output of ./md.js (injection suite: tests/test_md.mjs).
//     Absolute external URLs must be https (safeUrl()); http:// is refused.
//
//   * Honesty rules (owner-mandated, 2026-12-23): no ratings, no invented
//     counters, no "popular" badges. Popularity tracking is OMITTED entirely
//     (the repo has 0 stars today; API budget is better spent on release
//     metadata). Empty states say so plainly.
//
//   * Self-hosted Tier-2 player (owner directive 2026-12-23: "run full image
//     in browser should just be play, and not relink to original emulator but
//     our own cloned and credited in our look"). The runtime is fm1-emu (MIT
//     © 2026 Joakim Eriksson), VENDORED byte-for-byte at site/emu/ from
//     upstream's CI build of e8efd2af90113f96818f20a825807b8f816643ed —
//     provenance + zero-modification record: site/emu/VENDORED.md. Its
//     ?package=&name=&embed=1 contract was re-verified at that pin
//     (linkedFirmware(): absolute https package URLs only — a bad URL makes it
//     SILENTLY boot its own default firmware, so play.js mirrors the rule and
//     fails honestly; &name= label; &embed=1 device-only view). Play links are
//     built once in site.js (selfHostedPlayUrl) and resolved/mounted by
//     site/js/play.js on the /play/ route; the inline embed below mounts the
//     vendored runtime directly.
//
// GALLERY SOURCE DECISION (documented for the PR): screenshots are HOT-LINKED
// from stable GitHub release-asset URLs (each <img> re-resolves the 302 to a
// fresh signed URL per load; <img> needs no CORS). Mirroring binaries under
// site/img/releases/<tag>/ would mean changing the pages workflow and shipping
// copies per release — deferred until the catalog emitter populates
// `screenshots[]` (mirrored URLs would then ride along in the catalog).
// Release assets matching /-screen-\d+\.png$/ are the CI host-test renders.

import { renderMarkdown } from "./md.js";
import { selfHostedPlayUrl } from "./site.js";
import { pickPackageUrl, buildEmbedSrc } from "./play.js";

// ---------------------------------------------------------------- tiny DOM kit

const $ = (sel, root = document) => root.querySelector(sel);

/** createElement with props + children; string children become text nodes. */
function el(tag, props = {}, ...children) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(props)) {
    if (v === null || v === undefined || v === false) continue;
    if (k === "class") node.className = v;
    else if (k === "text") node.textContent = String(v);
    else if (k.startsWith("on") && typeof v === "function") node.addEventListener(k.slice(2), v);
    else if (k === "dataset") Object.assign(node.dataset, v);
    else node.setAttribute(k, v === true ? "" : String(v));
  }
  for (const child of children.flat()) {
    if (child === null || child === undefined || child === false) continue;
    node.append(child.nodeType ? child : document.createTextNode(String(child)));
  }
  return node;
}

/** Only https (absolute) or same-origin URLs may reach href/src. */
function safeUrl(raw) {
  if (typeof raw !== "string" || !raw) return null;
  try {
    const u = new URL(raw, document.baseURI);
    if (u.protocol === "https:" || u.origin === location.origin) return u.href;
    return null;
  } catch {
    return null;
  }
}

function fmtKiB(bytes) {
  return Number.isFinite(bytes) && bytes > 0 ? `${Math.max(1, Math.round(bytes / 1024))} KiB` : "?";
}

function fmtDate(iso) {
  try {
    return new Date(iso).toISOString().slice(0, 10); // YYYY-MM-DD (UTC)
  } catch {
    return null;
  }
}

// ------------------------------------------------------- cached GitHub access

const CACHE_TTL_MS = 30 * 60 * 1000;

function cacheGet(key) {
  try {
    const hit = JSON.parse(localStorage.getItem(`subfm1:${key}`) || "null");
    if (hit && typeof hit.t === "number" && "v" in hit) return { value: hit.v, at: hit.t };
    return null;
  } catch {
    return null;
  }
}

function cacheSet(key, value) {
  try {
    localStorage.setItem(`subfm1:${key}`, JSON.stringify({ t: Date.now(), v: value }));
  } catch { /* private mode etc. — caching is best-effort */ }
}

/** GET json with caching; falls back to a stale cache entry when reachable
 *  values are unavailable. Returns {ok, value, degraded?, error?}. */
async function apiJson(url, cacheKey) {
  const hit = cacheKey ? cacheGet(cacheKey) : null;
  try {
    const response = await fetch(url, { headers: { Accept: "application/vnd.github+json" } });
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const value = await response.json();
    if (cacheKey) cacheSet(cacheKey, value);
    return { ok: true, value };
  } catch (cause) {
    if (hit) return { ok: true, value: hit.value, degraded: true, error: cause.message };
    return { ok: false, error: cause.message };
  }
}

// ------------------------------------------------------------ GitHub URL bits

/** Parse OWNER/REPO from a github.com source URL. */
function parseRepoFromSource(sourceUrl) {
  const m = /^https:\/\/github\.com\/([^/]+)\/([^/]+)(?:\/|$)/.exec(sourceUrl || "");
  return m ? { owner: m[1], repo: m[2] } : null;
}

/** Parse owner/repo/tag/filename from a GitHub release artifact URL. */
function parseReleaseUrl(url) {
  const m = /^https:\/\/github\.com\/([^/]+)\/([^/]+)\/releases\/download\/([^/]+)\/([^/]+)$/.exec(url || "");
  return m ? { owner: m[1], repo: m[2], tag: m[3], file: m[4] } : null;
}

// Template constant, cited: .github/workflows/app-release.yml verifies release
// attestations with --signer-workflow zvenson/fm1-build/.github/workflows/build.yml
// (the reviewed builder fm1-build@v1). Repo-level fact, not per-app data.
const ATTESTATION_SIGNER_WORKFLOW = "zvenson/fm1-build/.github/workflows/build.yml";

/** Test-level labels derived ONLY from the catalog `channel` field (owner rule). */
function testLevelLabel(channel) {
  if (channel === "stable") return "stable channel — see the release notes for test evidence";
  if (channel === "beta") return "beta — host-render tested in CI; NOT bench-verified on real hardware yet";
  return "development channel — not installation-grade";
}

function boardLabel(board) {
  return { fm1: "M-VAVE FM-1", "smk37-pro": "SMK-37 Pro", "smk37-elite": "SMK-37 Elite", "mke-p37": "MKE-P37" }[board] || board;
}

/** Copy-to-clipboard with a select-and-Ctrl+C fallback (insecure contexts). */
function attachCopy(button, getText) {
  button.addEventListener("click", async () => {
    const text = getText();
    let done = false;
    try {
      await navigator.clipboard.writeText(text);
      done = true;
    } catch { /* insecure context or denied permission */ }
    if (!done) {
      const area = el("textarea", { text });
      area.style.position = "fixed";
      area.style.opacity = "0";
      document.body.append(area);
      area.select();
      setTimeout(() => area.remove(), 1500);
      button.textContent = "Selected — press Ctrl/Cmd+C";
      return;
    }
    const original = button.textContent;
    button.textContent = "Copied";
    setTimeout(() => { button.textContent = original; }, 1600);
  });
}

// ------------------------------------------------------------------- fetching

async function loadEntry(appId) {
  const response = await fetch(new URL("../../catalog.json", document.baseURI), { cache: "no-cache" });
  if (!response.ok) throw new Error(`HTTP ${response.status} fetching catalog.json`);
  const catalog = await response.json();
  const entry = (catalog.firmwares || []).find((f) => f && f.id === appId);
  return { catalog, entry };
}

/** Resolve the SubCore repository base URL from the repo's .gitmodules at
 *  view time (dynamic, never hard-coded). Returns "https://github.com/o/r" or
 *  null. The submodule gitlink SHA lives in the SUBCORE repo, so links must
 *  point there — not at this repo's tree. */
async function fetchSubcoreBase(repoInfo) {
  if (!repoInfo) return null;
  const key = `gitmodules:${repoInfo.owner}/${repoInfo.repo}`;
  const hit = cacheGet(key);
  const parse = (text) => {
    const m = /\[submodule\s+"firmware\/subcore"\][^[]*?url\s*=\s*(\S+)/.exec(text || "");
    if (!m) return null;
    const url = m[1].trim();
    const gm = /^(?:https:\/\/github\.com\/|git@github\.com:)([^/]+)\/([^/]+?)(?:\.git)?\/?$/.exec(url);
    return gm ? `https://github.com/${gm[1]}/${gm[2]}` : null;
  };
  try {
    const response = await fetch(`https://raw.githubusercontent.com/${repoInfo.owner}/${repoInfo.repo}/main/.gitmodules`);
    if (!response.ok) throw new Error(`HTTP ${response.status}`);
    const base = parse(await response.text());
    if (base) { cacheSet(key, base); return base; }
    throw new Error(".gitmodules has no firmware/subcore url");
  } catch {
    return hit ? hit.value : null; // stale cache still better than nothing
  }
}

// ------------------------------------------------------------------ sections

function section(id, title, subtitle) {
  const sec = el("section", { class: "panel app-section", id });
  if (title) sec.append(el("h2", { id: `${id}-title`, text: title }, ));
  if (subtitle) sec.append(el("p", { class: "note", text: subtitle }));
  $("#app-main").append(sec);
  return sec;
}

function noteRow(container, text, className = "note") {
  container.append(el("p", { class: className, text }));
}

/** Labelled external link; degrades to honest text when the URL is unsafe. */
function linkButton(href, label, extraClass = "chip-link") {
  const url = safeUrl(href);
  if (!url) return el("span", { class: "note", text: `${label} (link unavailable)` });
  return el("a", { class: extraClass, href: url, rel: "noopener noreferrer", target: "_blank" }, label);
}

function chipList(items, cls = "badge") {
  if (!items || !items.length) return el("span", { class: "note", text: "none listed" });
  return el("div", { class: "chips" }, ...items.map((t) => el("span", { class: cls, text: t })));
}

/** Screenshot candidates, best first: catalog `screenshots[]`/`screenshot`
 *  (emitter-supplied, wins when present), then release host-test assets sorted
 *  by their numeric timestamp DESC (latest state first — e.g. 8500 before 1000). */
function pickShots(entry, release) {
  const out = [];
  const push = (u) => { const s = safeUrl(u); if (s && !out.includes(s)) out.push(s); };
  if (Array.isArray(entry.screenshots)) entry.screenshots.forEach(push);
  push(entry.screenshot);
  const screenAssets = (release?.assets || [])
    .filter((a) => /-screen-(\d+)\.png$/i.test(a?.name || ""))
    .sort((a, b) => Number(/-(\d+)\.png$/i.exec(b.name)[1]) - Number(/-(\d+)\.png$/i.exec(a.name)[1]));
  screenAssets.forEach((a) => push(a.browser_download_url));
  return out;
}

// ---- 1. Hero: screenshot, name+version, maker card, tag chips, description

function renderHero(entry, release) {
  const sec = section("app-hero");
  sec.removeAttribute("aria-labelledby");
  sec.classList.add("hero-detail");
  sec.setAttribute("aria-label", `${entry.name} — overview`);

  const shot = pickShots(entry, release)[0];
  const fallbackArt = () => el("div", { class: "hero-shot hero-shot-fallback", role: "img", "aria-label": `${entry.name}: no screenshot published yet` },
    el("img", { src: "../../img/logo.svg", alt: "", width: "96", height: "96" }));
  let art;
  if (shot) {
    art = el("img", { class: "hero-shot", src: shot, alt: `Screenshot of ${entry.name} (host-rendered screen from the release assets)`, loading: "eager", referrerpolicy: "no-referrer" });
    art.addEventListener("error", () => art.replaceWith(fallbackArt()), { once: true });
  } else {
    art = fallbackArt();
  }

  const versionChip = el("span", { class: "version-badge" },
    el("code", { text: `v${entry.version}` }),
    entry.channel && entry.channel !== "stable" ? el("span", { class: `badge channel-${entry.channel}`, text: entry.channel }) : null);

  const makerRows = [el("dt", { text: "Maker" }), el("dd", { text: entry.author })];
  const makerRepo = parseRepoFromSource(entry.source);
  if (makerRepo) {
    makerRows.push(el("dt", { text: "GitHub" }),
      el("dd", {}, linkButton(`https://github.com/${makerRepo.owner}`, `${makerRepo.owner} (project org/user)`)));
  }

  sec.append(
    el("div", { class: "hero-art" }, art),
    el("div", { class: "hero-text" },
      el("h1", { id: "app-title" }, entry.name, " ", versionChip),
      el("p", { class: "tagline", text: entry.description }),
      el("div", { class: "maker-card" }, el("dl", {}, ...makerRows)),
      chipList(entry.tags || []),
    ),
  );
  if (release?.degraded) noteRow(sec, "Some release metadata below is shown from cache (GitHub was unreachable on this load).");
}

// ---- 2. Action row: Play in browser (+ lazy inline embed), docs, feedback, tools

function renderActions(entry) {
  const sec = section("app-actions", "Play, read, talk");
  const row = el("div", { class: "action-row" });

  // Self-hosted player route: /play/ resolves this entry from catalog.json and
  // mounts the VENDORED fm1-emu runtime same-origin (site/js/play.js).
  // Same-tab on purpose — it is our page now ("just be play", owner directive
  // 2026-12-23), and the /play/ crumb + browser back both return here.
  const playHref = entry.emulator_fallback !== false ? selfHostedPlayUrl(entry, "../../") : null;
  if (playHref) {
    row.append(el("a", {
      class: "button primary-action", href: playHref,
      // Label-in-Name (WCAG 2.5.3): the accessible name must CONTAIN the
      // visible label text — Lighthouse flagged the earlier phrasing
      // ("Play TWOOP in the browser — …") on 2026-12-23.
      "aria-label": `Play in browser — ${entry.name} ${entry.version}, full firmware image (SubFM-1 self-hosted player)`,
    }, "▶ Play in browser"));
  }

  // Docs / cheat-sheet anchor: the rendered README below IS the cheat sheet.
  row.append(linkButton("#app-docs", "Controls & docs ↓"));
  // Feedback to the maker: GitHub issues, prefilled (repo derived from source).
  const repo = parseRepoFromSource(entry.source) || parseReleaseUrl(entry.artifact?.url);
  if (repo) {
    const issues = `https://github.com/${repo.owner}/${repo.repo}/issues/new?title=${encodeURIComponent(`[${entry.name} v${entry.version}] feedback`)}`;
    row.append(linkButton(issues, "Feedback to the maker (GitHub issues)"));
    // Tools: the desktop installer that ships in this repo (repo-level fact).
    row.append(linkButton(`https://github.com/${repo.owner}/${repo.repo}/blob/main/tools/fm1_install.py`, "Desktop installer (tools/fm1_install.py)"));
  }
  sec.append(row);

  if (playHref) {
    // Internal links as plain same-tab anchors (linkButton would force
    // target=_blank, wrong for our own routes); external upstream credit keeps
    // linkButton's new-tab + noopener treatment.
    const internalLink = (href, label) => el("a", { href }, label);
    sec.append(el("p", { class: "note action-note" },
      "“Play in browser” runs the actual .fwsc image — CPU, screen, keys, audio — fully in your browser via ",
      internalLink("../../play/", "SubFM-1's self-hosted player"),
      ", built on the vendored ",
      linkButton("https://github.com/joakimeriksson/fm1-emu", "fm1-emu"),
      " runtime (MIT © Joakim Eriksson; provenance and licence: ",
      internalLink("../../emu/VENDORED.md", "VENDORED.md"), ")."));
    // Inline embed toggle — LAZY on purpose: the multi-MB emulator WASM loads
    // only on click, keeping first paint light for readers who want the facts.
    // The iframe mounts the VENDORED runtime at site/emu/ (same-origin on the
    // live site), NOT upstream's domain — owner directive 2026-12-23.
    // Sizing rationale (measured 2026-12-23 against the vendored copy @ pin
    // e8efd2af, 960px viewport): the embed=1 view is ~820px tall with NO
    // horizontal overflow at production widths; 860px gives headroom, narrower
    // screens scroll inside the frame.
    const pkg = pickPackageUrl(entry);
    const frameHost = el("div", { class: "embed-host", id: "embed-frame-host", hidden: true });
    const toggle = el("button", {
      class: "quiet-action", type: "button", "aria-expanded": "false", "aria-controls": "embed-frame-host",
    }, "▷ Or play right here (loads the player inline)");
    toggle.addEventListener("click", () => {
      const open = frameHost.hidden;
      frameHost.hidden = !open;
      toggle.setAttribute("aria-expanded", String(open));
      toggle.textContent = open ? "▽ Hide the inline player" : "▷ Or play right here (loads the player inline)";
      if (open && !frameHost.firstChild) {
        if (!pkg) {
          // Honest failure instead of a guessed mount: no https package URL in
          // the catalog entry means the vendored runtime would silently boot
          // ITS OWN default firmware (linkedFirmware() rejects non-absolute-
          // https URLs) — playing the wrong synth while claiming this one.
          frameHost.append(el("p", { class: "note error" },
            `This catalog entry lists no usable https package URL, so the inline player cannot verify what it would run. ` +
            "Use “▶ Play in browser” above (it reports the same honestly) or install to real hardware instead."));
        } else {
          const pageBase = new URL("../../emu/index.html", document.baseURI).href;
          frameHost.append(el("iframe", {
            src: buildEmbedSrc(pageBase, pkg, String(entry.name ?? entry.id ?? "")),
            title: `SubFM-1 self-hosted player running ${entry.name} (vendored fm1-emu runtime)`,
            allow: "autoplay", loading: "lazy", referrerpolicy: "no-referrer", class: "embed-frame",
          }));
          frameHost.append(el("p", { class: "note" },
            "Inline player: SubFM-1 chassis over the vendored fm1-emu runtime (MIT © Joakim Eriksson); " +
            "press Start inside it to boot. Computer keyboard plays the synth."));
        }
      }
    });
    sec.append(toggle, frameHost);
  } else {
    noteRow(sec, "This app opted out of the browser-emulator fallback (emulator_fallback: false in its catalog entry). Use the web flasher on real hardware instead.");
  }
}

// ---- 3. Install row: web flasher primary + mirror-first direct download

function renderInstall(entry) {
  const sec = section("app-install", "Install it on a real FM-1");
  const row = el("div", { class: "action-row" });
  row.append(el("a", { class: "button primary-action", href: `../../flasher/?fw=${encodeURIComponent(entry.id)}` },
    "Open in web flasher"));
  row.append(el("p", { class: "note action-note" },
    "The flasher writes to the device over USB MIDI: it verifies the package SHA-256 against this catalog entry, saves a backup first, and asks before every write. Chromium-based desktop browsers only (Chrome/Edge/Brave/Opera class) — ",
    linkButton("../../rescue/", "read the rescue guide"), " before your first flash."));

  const urls = Array.isArray(entry.artifact?.urls) ? entry.artifact.urls : [];
  const direct = [...urls, entry.artifact?.url].map(safeUrl).find(Boolean);
  if (direct) {
    row.append(el("a", {
      class: "chip-link download-link", href: direct, download: "",
      // No aria-label override: the visible text IS the accessible name
      // (Label-in-Name / axe label-content-name-mismatch — Lighthouse flagged
      // the earlier paraphrasing on 2026-12-23). Size + version live in the
      // visible label too, so nothing is lost.
    }, `⬇ Direct .fwsc download (${entry.name} ${entry.version}, ${fmtKiB(entry.artifact?.size_bytes)})`));
  }
  if (entry.artifact?.sha256) {
    const copy = el("button", { class: "copy-button", type: "button" }, "Copy SHA-256");
    attachCopy(copy, () => entry.artifact.sha256);
    row.append(copy);
    row.append(el("p", { class: "note mono-wrap" }, `SHA-256: ${entry.artifact.sha256}`));
  }
  sec.append(row);
}

// ---- 4. Facts panel ("About it")

function renderFacts(entry, release, pin, subcoreBase) {
  const sec = section("app-facts", "About it");
  const dl = el("dl", { class: "facts" });
  const row = (name, ...valueNodes) => dl.append(el("dt", { text: name }), el("dd", {}, ...valueNodes));

  row("Engines / capabilities", chipList([...(entry.tags || []), ...(entry.boards || []).map(boardLabel)]));
  row("Runs on", chipList((entry.boards || ["fm1"]).map(boardLabel)));
  if (release && !release.degraded) {
    row("Released", fmtDate(release.published_at) || "—", " · ", linkButton(release.html_url, "What's new (release notes)"));
  } else if (release?.degraded) {
    row("Released", el("span", { class: "note" }, "(from cache — GitHub unreachable on this load)"));
  } else {
    row("Released", el("span", { class: "note" }, "unavailable right now (GitHub API unreachable)"));
  }
  row("Package size", fmtKiB(entry.artifact?.size_bytes));
  row("Licence", `${entry.license} — releases ship complete corresponding source (app dir + pinned SubCore commit)`);

  const rel = parseReleaseUrl(entry.artifact?.url);
  const src = parseRepoFromSource(entry.source) || rel;
  if (src && rel) {
    row("Source at tag", linkButton(`https://github.com/${src.owner}/${src.repo}/tree/${rel.tag}/apps/${entry.id}`, `apps/${entry.id} @ ${rel.tag}`));
  } else if (src) {
    row("Source", linkButton(entry.source || `https://github.com/${src.owner}/${src.repo}`, "repository"));
  }
  if (rel) {
    const base = entry.artifact.url.split("/").slice(0, -1).join("/");
    row("Downloadable extras", linkButton(`${base}/firmware.json`, "firmware.json"), " · ", linkButton(`${base}/SHA256SUMS`, "SHA256SUMS"));
  }
  row("Rescue / rollback", linkButton("../../rescue/", "backup & rescue guide"),
    " — hold OCT- at power-on for the USB rescue route; back up before every flash");
  row("Flash-chip compatibility",
    "SubCore-based builds carry the platform work for the newer UC25HQ80 flash chip (JEDEC 0xB36014); community reports and caveats live in the ",
    linkButton("../../rescue/", "rescue guide"));
  row("Identity", el("code", { text: entry.identity }),
    " — the string this firmware reports over USB MIDI while it runs");
  row("Minimum SubCore", entry.min_subcore || "?");
  if (pin) {
    const sha = String(pin).slice(0, 40);
    const label = `fm-1-subcore @ ${sha.slice(0, 12)}…${entry.min_subcore ? ` (${entry.min_subcore})` : ""}`;
    row("Base", subcoreBase ? linkButton(`${subcoreBase}/tree/${sha}`, label) : label);
  } else {
    row("Base", "fm-1-subcore (pinned-commit lookup unavailable right now — see firmware/subcore in the repository)");
  }
  row("Build provenance", `CI-built from tag ${rel?.tag || "?"}; packages carry GitHub artifact attestations via ${ATTESTATION_SIGNER_WORKFLOW.split("/")[0]}@v1 (workflow: .github/workflows/app-release.yml)`);
  row("Test level", testLevelLabel(entry.channel));
  row("Popularity", el("span", { class: "note" },
    "no ratings system yet — this hub deliberately tracks none; feedback travels through GitHub issues"));
  sec.append(dl);
}

// ---- 5. Gallery ("Look at it") — carousel from catalog + release assets

function renderGallery(entry, release) {
  const shots = pickShots(entry, release);
  const sec = section("app-gallery", "Look at it",
    shots.length ? "Host-rendered screens from the release assets — CI renders these natively, from the same engine the device runs." : "");
  if (!shots.length) {
    noteRow(sec, "No screenshots published for this release yet. Host-test screen renders appear here automatically once the release carries *-screen-*.png assets or the catalog lists them under screenshots[].", "note warn");
    return;
  }
  const imgs = shots.map((src, i) => el("img", {
    class: "gallery-img", src, alt: `Host-test screen render ${i + 1} of ${shots.length} for ${entry.name}`,
    loading: i === 0 ? "eager" : "lazy", referrerpolicy: "no-referrer", hidden: i !== 0,
  }));
  let index = 0;
  const counter = el("span", { class: "note gallery-counter" });
  const dots = el("div", { class: "gallery-dots", role: "tablist", "aria-label": "Screenshots" });
  const show = (next) => {
    index = ((next % shots.length) + shots.length) % shots.length;
    imgs.forEach((img, i) => { img.hidden = i !== index; });
    [...dots.children].forEach((dot, i) => dot.setAttribute("aria-selected", String(i === index)));
    counter.textContent = `${index + 1} / ${shots.length}`;
  };
  shots.forEach((_, i) => dots.append(el("button", {
    class: "gallery-dot", type: "button", role: "tab", "aria-label": `Show screenshot ${i + 1}`, onclick: () => show(i),
  })));
  const stage = el("div", { class: "gallery-stage", tabIndex: "0", "aria-label": `${entry.name} screenshot gallery; arrow keys navigate` },
    el("div", { class: "gallery-viewport" }, ...imgs),
    el("div", { class: "gallery-controls" },
      el("button", { class: "gallery-nav", type: "button", "aria-label": "Previous screenshot", onclick: () => show(index - 1) }, "‹"),
      dots, counter,
      el("button", { class: "gallery-nav", type: "button", "aria-label": "Next screenshot", onclick: () => show(index + 1) }, "›"),
    ),
  );
  stage.addEventListener("keydown", (event) => {
    if (event.key === "ArrowLeft") { show(index - 1); event.preventDefault(); }
    if (event.key === "ArrowRight") { show(index + 1); event.preventDefault(); }
  });
  sec.append(stage);
  show(0);
  // A dead asset drops its slide rather than showing a broken icon.
  imgs.forEach((img, i) => img.addEventListener("error", () => {
    if (shots.length === 1) { img.replaceWith(el("p", { class: "note warn" }, "The listed screenshot could not be loaded.")); return; }
    img.hidden = true;
    if (i === index) show(index + 1);
  }, { once: true }));
}

// ---- 6. Docs panel ("Play settings") — README.md rendered, sanitized

async function renderDocs(entry) {
  const sec = section("app-docs", "Play settings & controls",
    "Rendered live from the app's own README.md at the release tag — the maintainer's source of truth, sanitised by this site's markdown renderer (no raw HTML survives; see tests/test_md.mjs).");
  const body = el("div", { class: "md-body", id: "docs-body" });
  sec.append(body);
  const rel = parseReleaseUrl(entry.artifact?.url);
  const src = parseRepoFromSource(entry.source) || rel;
  const candidates = [];
  if (src && rel) candidates.push({ ref: rel.tag, viaTag: true });
  if (src) candidates.push({ ref: "main", viaTag: false });
  for (const cand of candidates) {
    const url = `https://raw.githubusercontent.com/${src.owner}/${src.repo}/${cand.ref}/apps/${entry.id}/README.md`;
    let markdown;
    try {
      const response = await fetch(url);
      if (!response.ok) continue;
      markdown = await response.text();
    } catch {
      continue; // try the next candidate (e.g. fall back to main)
    }
    body.innerHTML = renderMarkdown(markdown, { baseUrl: url }); // sanitized by md.js (tested)
    if (!cand.viaTag) noteRow(sec, "(rendered from branch main — the release-tag fetch failed)", "note warn");
    const blobUrl = src && rel
      ? `https://github.com/${src.owner}/${src.repo}/blob/${cand.ref}/apps/${entry.id}/README.md`
      : null;
    if (blobUrl) body.append(linkButton(blobUrl, "View this README on GitHub"));
    return;
  }
  noteRow(sec, "No README.md found for this app at the release tag or on main — the maintainer hasn't shipped docs yet. The catalog description above is the only summary.", "note warn");
  if (src) body.append(linkButton(`https://github.com/${src.owner}/${src.repo}/tree/main/apps/${entry.id}`, "Browse apps/ in the repository"));
}

// ---- 7. Provenance & Tests panel ("Test it")

function renderProvenance(entry, release, runs) {
  const sec = section("app-tests", "Provenance & tests",
    "What CI did to this package, and how you can verify it yourself.");
  const rel = parseReleaseUrl(entry.artifact?.url);
  const src = parseRepoFromSource(entry.source) || rel;
  const dl = el("dl", { class: "facts" });
  const row = (name, ...nodes) => dl.append(el("dt", { text: name }), el("dd", {}, ...nodes));

  // CI run link(s) for the release tag: catalog-supplied provenance.ci_run
  // wins (schema addition); otherwise derive from the Actions API at view time.
  const provRun = safeUrl(entry.provenance?.ci_run);
  if (provRun) {
    row("CI build run", linkButton(provRun, "workflow run for this release"));
  } else if (runs?.ok && src) {
    // Filter client-side by head_branch: tag-pushed runs may report the tag
    // (or the branch that produced it) inconsistently server-side.
    const matching = (runs.value?.workflow_runs || [])
      .filter((r) => r.head_branch === rel?.tag || (r.display_title || "").includes(rel?.tag || "\u0000"));
    const shown = matching.length ? matching : (runs.value?.workflow_runs || []);
    for (const run of shown.slice(0, 3)) {
      const state = [run.display_title || run.name, run.status, run.conclusion].filter(Boolean).join(" — ");
      row("CI build run", linkButton(run.html_url, state));
    }
    if (!matching.length) {
      noteRow(sec, "(no run lists this tag exactly — showing recent runs of the release workflow)", "note");
    }
    if (runs.degraded) noteRow(sec, "(run list from cache — GitHub was unreachable on this load)");
  } else {
    row("CI build run", el("span", { class: "note" },
      src ? `unavailable right now — the workflow history lives at github.com/${src.owner}/${src.repo}/actions` : "source repository unknown"));
  }

  row("Attestation", `GitHub artifact attestations via ${ATTESTATION_SIGNER_WORKFLOW} (see .github/workflows/app-release.yml)`);
  if (rel && src) {
    row("Published", release && !release.degraded && release.published_at
      ? `${fmtDate(release.published_at)} (UTC) — ${linkButton(release.html_url, "release page")}`
      : el("span", { class: "note" }, "release date unavailable right now"));
  }
  row("Host-test evidence", "the screen renders in “Look at it” above are CI host-test output — a native render of the same engine the device runs (tools/build_app.py --host-tests)");
  row("Test level", testLevelLabel(entry.channel));
  sec.append(dl);

  if (rel && src) {
    const verifyCmd = `gh attestation verify ${rel.file} --repo ${src.owner}/${src.repo} --signer-workflow ${ATTESTATION_SIGNER_WORKFLOW} --source-ref refs/tags/${rel.tag}`;
    const copy = el("button", { class: "copy-button", type: "button" }, "Copy");
    attachCopy(copy, () => verifyCmd);
    sec.append(
      el("h3", { class: "subhead" }, "Verify it yourself"),
      el("p", { class: "note" }, "Download the package (install row above), then run with the GitHub CLI — this checks the artifact attestation against the signer workflow:"),
      el("div", { class: "code-row" }, el("pre", { class: "code-block" }, el("code", { text: verifyCmd })), copy),
    );
  }
  if (entry.artifact?.sha256) {
    const copy = el("button", { class: "copy-button", type: "button" }, "Copy SHA-256");
    attachCopy(copy, () => entry.artifact.sha256);
    sec.append(el("h3", { class: "subhead" }, "Checksums"),
      el("p", { class: "mono-wrap note" }, entry.artifact.sha256), copy);
  }
}

// ---- 8. Family ("Built on SubCore") + related sections

function siblingItem(sibling) {
  return el("li", {},
    linkButton(sibling.homepage || sibling.source || "../../", `${sibling.name} v${sibling.version}`),
    el("span", { class: "note" }, sibling.description ? ` — ${sibling.description}` : ""));
}

function renderFamily(catalog, entry, pin, subcoreBase) {
  const sec = section("app-family", `Built on ${entry.min_subcore || "SubCore"}`,
    "Every catalog app pinned to this SubCore generation — the family this app belongs to.");
  const siblings = (catalog.firmwares || []).filter((f) => f && f.id !== entry.id && f.min_subcore === entry.min_subcore);
  if (siblings.length) {
    sec.append(el("ul", { class: "family-list" }, ...siblings.map(siblingItem)));
  } else {
    noteRow(sec, `This is the only app in the catalog pinned to ${entry.min_subcore || "this SubCore generation"} so far. New apps claiming the same pin join this list automatically.`, "note");
  }
  if (pin && subcoreBase) {
    const sha = String(pin);
    sec.append(el("p", { class: "note base-line" },
      "Base: ",
      linkButton(`${subcoreBase}/tree/${sha}`, `fm-1-subcore @ ${sha.slice(0, 12)}…`),
      ` — exact submodule commit, resolved from the repository's firmware/subcore pointer at view time${entry.min_subcore ? ` (tag ${entry.min_subcore})` : ""}.`));
  } else {
    noteRow(sec, "Base: fm-1-subcore (exact pinned-commit lookup unavailable right now — see firmware/subcore in the repository).", "note");
  }
}

function renderRelated(catalog, entry) {
  const sameAuthor = (catalog.firmwares || []).filter((f) => f && f.id !== entry.id && f.author === entry.author);
  const secAuthor = section("app-more-maker", `More by ${entry.author}`);
  if (sameAuthor.length) {
    secAuthor.append(el("ul", { class: "family-list" }, ...sameAuthor.map(siblingItem)));
  } else {
    noteRow(secAuthor, "Nothing else by this maker in the catalog yet.", "note");
  }

  const myTags = new Set(entry.tags || []);
  const scored = (catalog.firmwares || [])
    .filter((f) => f && f.id !== entry.id)
    .map((f) => ({ f, overlap: (f.tags || []).filter((t) => myTags.has(t)).length }))
    .filter((x) => x.overlap > 0)
    .sort((a, b) => b.overlap - a.overlap);
  const secLike = section("app-like", "Like this");
  if (scored.length) {
    secLike.append(el("ul", { class: "family-list" }, ...scored.slice(0, 8).map(({ f, overlap }) =>
      el("li", {},
        linkButton(f.homepage || f.source || "../../", `${f.name} v${f.version}`),
        el("span", { class: "note" }, ` — shares ${overlap} tag${overlap === 1 ? "" : "s"}: ${(f.tags || []).filter((t) => myTags.has(t)).join(", ")}`)))));
  } else {
    noteRow(secLike, "No tag-overlapping apps in the catalog yet — the grid fills in as releases publish.", "note");
  }
}

// ---- 9. Find the source

function renderSourceFindability(entry, pin, subcoreBase) {
  const sec = section("app-source", "Find the source");
  const rel = parseReleaseUrl(entry.artifact?.url);
  const src = parseRepoFromSource(entry.source) || rel;
  const dl = el("dl", { class: "facts" });
  const row = (name, ...nodes) => dl.append(el("dt", { text: name }), el("dd", {}, ...nodes));

  if (src && rel) {
    row("App source at tag", linkButton(`https://github.com/${src.owner}/${src.repo}/tree/${rel.tag}/apps/${entry.id}`, `github.com/${src.owner}/${src.repo} @ ${rel.tag}`));
  } else if (src) {
    row("App source", linkButton(entry.source || `https://github.com/${src.owner}/${src.repo}`, "repository"));
  }
  row("Platform", "fm-1-subcore — the SubCore base every app here builds on",
    pin ? el("span", {}, " · pinned at ", el("code", { text: String(pin).slice(0, 12) })) : null,
    subcoreBase ? linkButton(subcoreBase, "repository") : null);
  row("Licensing chain", src
    ? linkButton(`https://github.com/${src.owner}/${src.repo}/blob/main/LICENSING.md`, "LICENSING.md (credits, vendored register, licence scope)")
    : "LICENSING.md in the repository root");
  const copy = el("button", { class: "copy-button", type: "button" }, "Copy catalog entry (JSON)");
  attachCopy(copy, () => JSON.stringify(entry, null, 2));
  row("Catalog entry", copy, " · ", linkButton("../../catalog.json", "full catalog.json"));
  sec.append(dl);
  sec.append(el("p", { class: "note" },
    "This hub is machine-consumable: everything above is one entry of catalog.json (schema: docs/catalog.schema.json) — the same file the web flasher reads and other hubs can pull."));
}

// ---------------------------------------------------------------------- boot

function appIdFromPage() {
  const explicit = document.body?.dataset?.appId;
  if (explicit) return explicit;
  const m = /^\/app\/([^/]+)\//.exec(location.pathname);
  return m ? decodeURIComponent(m[1]) : null;
}

function fatal(message) {
  const main = $("#app-main");
  if (!main) return;
  const alert = el("section", { class: "panel", role: "alert" },
    el("h2", { text: "This page could not load its data" }),
    el("p", { class: "note error-note", text: message }),
    el("p", { class: "note" }, "The catalog is plain JSON at "),
  );
  const p = alert.querySelectorAll("p")[1];
  p.append(linkButton("../../catalog.json", "catalog.json"), ", or browse the ", linkButton("../../", "hub home"), ". Nothing was fabricated to fill the gaps.");
  main.append(alert);
}

async function boot() {
  if (typeof document === "undefined" || !$("#app-main")) return; // imported elsewhere: stay inert
  const appId = appIdFromPage();
  if (!appId) {
    fatal("No app id found (expected /app/<id>/ or <body data-app-id>).");
    return;
  }
  let catalog;
  let entry;
  try {
    ({ catalog, entry } = await loadEntry(appId));
  } catch (cause) {
    fatal(`catalog.json could not be loaded (${cause.message}).`);
    return;
  }
  if (!entry) {
    fatal(`The catalog has no entry with id “${appId}”. It may not be published yet — this hub lists releases only, never placeholders.`);
    return;
  }

  document.title = `${entry.name} v${entry.version} — SubFM-1`;
  const desc = $("meta[name=description]");
  if (desc) desc.setAttribute("content", `${entry.description} Install via the SubFM-1 web flasher or play it in the browser. Built on SubCore.`);

  // View-time GitHub enrichment — each fetch independently degradable; every
  // section renders (with honest notes) even if all three fail.
  const rel = parseReleaseUrl(entry.artifact?.url);
  const src = parseRepoFromSource(entry.source) || rel;
  const [release, runs, pin, subcoreBase] = await Promise.all([
    rel ? apiJson(`https://api.github.com/repos/${rel.owner}/${rel.repo}/releases/tags/${encodeURIComponent(rel.tag)}`, `release:${rel.owner}/${rel.repo}:${rel.tag}`) : Promise.resolve(null),
    rel && src ? apiJson(`https://api.github.com/repos/${src.owner}/${src.repo}/actions/workflows/app-release.yml/runs?per_page=30`, `runs:${src.owner}/${src.repo}`) : Promise.resolve(null),
    src ? apiJson(`https://api.github.com/repos/${src.owner}/${src.repo}/contents/firmware/subcore`, `pin:${src.owner}/${src.repo}`).then((r) => (r.ok && r.value?.type === "submodule" ? { ...r, value: r.value.sha } : r.ok ? { ok: false, error: "not a submodule pointer" } : r)) : Promise.resolve(null),
    fetchSubcoreBase(src),
  ]);

  const releaseValue = release?.ok
    ? { ...release.value, degraded: !!release.degraded } // unwrap: renderers expect the release object itself
    : null;
  renderHero(entry, releaseValue);
  renderActions(entry);
  renderInstall(entry);
  renderFacts(entry, releaseValue, pin?.ok ? pin.value : null, subcoreBase);
  renderGallery(entry, releaseValue);
  await renderDocs(entry);
  renderProvenance(entry, releaseValue, runs?.ok ? runs : null);
  renderFamily(catalog, entry, pin?.ok ? pin.value : null, subcoreBase);
  renderRelated(catalog, entry);
  renderSourceFindability(entry, pin?.ok ? pin.value : null, subcoreBase);

  // Breadcrumb back to the grid.
  $("#app-main").prepend(el("nav", { class: "crumb", "aria-label": "Breadcrumb" },
    linkButton("../../", "← All apps")));

  // Success: drop the static no-JS fallback block (it stays for no-JS visitors
  // and for failures — fatal() never removes it).
  const fallback = $("#static-fallback");
  if (fallback) fallback.remove();
}

boot();