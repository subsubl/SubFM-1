// SPDX-License-Identifier: GPL-3.0-only
// sync-app-assets.mjs — derive the site's per-app assets from repo sources.
// Runs as `pregenerate` (and manually via `pnpm sync`). Reads ONLY:
//   site/catalog.json          (the catalog the pipeline commits)
//   apps/<id>/docs/screens/    (curated device-screen renders)
//   apps/<id>/screen.png       (single-screen fallback, e.g. TWOOP)
//   apps/<id>/README.md        (musician-first docs -> feature highlights)
// Writes INTO web/public/ (never touches apps/ or site/ contracts):
//   public/img/logo.svg                  (favicon/mark, carried from site/img)
//   public/img/apps/<id>/*.png           (gallery copies)
//   public/data/gallery.json             ({ id: { screens[], highlights[] } })
// Nothing here edits a generator contract or a vendored byte.
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, writeFileSync } from 'node:fs'
import { join, dirname } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const webRoot = join(here, '..')
const repoRoot = join(webRoot, '..')
const pub = join(webRoot, 'public')

function readJson(p) {
  return JSON.parse(readFileSync(p, 'utf8'))
}

// NOTE: the brand mark lives at web/public/img/logo.svg as a TRACKED source
// asset (moved out of site/img/ in the Nuxt migration); nothing to sync.

// ---- catalog schema (R2): carry docs/catalog.schema.json into public/ so the
// runtime fetch can be validated against the REAL schema document, not a
// hand-maintained mirror. Derived artifact -> gitignored like gallery.json.
const schemaSrc = join(repoRoot, 'docs', 'catalog.schema.json')
if (existsSync(schemaSrc)) {
  mkdirSync(join(pub, 'schema'), { recursive: true })
  cpSync(schemaSrc, join(pub, 'schema', 'catalog.schema.json'))
  console.log('sync: docs/catalog.schema.json -> public/schema/catalog.schema.json')
} else {
  console.warn('sync: WARNING docs/catalog.schema.json missing; runtime validation falls back to the structural checker')
}

// ---- catalog -> which apps need galleries ----
const catPath = join(repoRoot, 'site', 'catalog.json')
const catalog = readJson(catPath)
const ids = (catalog.firmwares || []).map((f) => f.id).filter(Boolean)

// Representative-frame priority for the CARD hero art (owner's favorite
// visuals first): files whose names echo hero/main/react/spectrum/burst lead,
// everything else stays alphabetical. The detail-page carousel keeps this order.
const HERO_PRIORITY = [/hero/i, /main/i, /react-/i, /spectrum/i, /burst/i, /speakers/i, /menu-/i]
function screenSortKey(name) {
  const base = name.replace(/\.png$/i, '')
  for (let i = 0; i < HERO_PRIORITY.length; i++) {
    if (HERO_PRIORITY[i].test(base)) return [i, base]
  }
  return [HERO_PRIORITY.length, base]
}

const gallery = {}
for (const id of ids) {
  const names = []
  const screenDirs = [
    join(repoRoot, 'apps', id, 'docs', 'screens'),
  ]
  for (const d of screenDirs) {
    if (!existsSync(d)) continue
    for (const f of readdirSync(d)) {
      if (/\.png$/i.test(f)) names.push(f)
    }
  }
  names.sort((a, b) => {
    const [ka, va] = screenSortKey(a)
    const [kb, vb] = screenSortKey(b)
    return ka - kb || va.localeCompare(vb)
  })
  const screens = names.map((f) => {
    const destDir = join(pub, 'img', 'apps', id)
    mkdirSync(destDir, { recursive: true })
    cpSync(join(repoRoot, 'apps', id, 'docs', 'screens', f), join(destDir, f))
    return `img/apps/${id}/${f}`
  })
  // single-screen apps (TWOOP ships apps/<id>/screen.png)
  const single = join(repoRoot, 'apps', id, 'screen.png')
  if (!screens.length && existsSync(single)) {
    const destDir = join(pub, 'img', 'apps', id)
    mkdirSync(destDir, { recursive: true })
    cpSync(single, join(destDir, 'screen.png'))
    screens.push(`img/apps/${id}/screen.png`)
  }

  // ---- feature highlights distilled from the musician-first README ----
  // First bullet list under a "what it does / features"-ish heading; each item
  // reduces to its FIRST SENTENCE (the lead claim, never a mid-word cut).
  // Fallback when an app has no such section: first sentences of the intro
  // paragraph(s) under the H1. Cap 4, max ~70 chars each.
  let highlights = []
  const readmePath = join(repoRoot, 'apps', id, 'README.md')
  if (existsSync(readmePath)) {
    const lines = readFileSync(readmePath, 'utf8').split(/\r?\n/)
    const stripMd = (s) => s
      .replace(/\*\*(.+?)\*\*/g, '$1')
      .replace(/\*(.+?)\*/g, '$1')
      .replace(/`([^`]+)`/g, '$1')
      .replace(/\[(.+?)\]\(.+?\)/g, '$1')
      .trim()
    const firstSentence = (s) => {
      // A sentence runs until the first .!? that is NOT part of a version-like
      // token (0.1, v0.3); oversized fragments truncate at a word boundary.
      const m = /^((?:[^.!?]|\.(?!\s|$)){3,110}?)([.!?](?=\s|$)|$)/.exec(s)
      let out = m ? m[1] + (m[2] || '') : s
      if (out.length > 95) {
        const cut = out.slice(0, 95)
        const sp = cut.lastIndexOf(' ')
        out = (sp > 50 ? cut.slice(0, sp) : cut) + '…'
      }
      return out.replace(/\s+/g, ' ').trim()
    }
    const fromBullets = () => {
      const picked = []
      let inSection = false
      for (const line of lines) {
        const h = /^#{2,3}\s+(.*)$/.exec(line)
        if (h) {
          const t = h[1].toLowerCase()
          inSection = /what it does|features|highlights|voices|you get|controls/.test(t)
          continue
        }
        if (!inSection) continue
        const li = /^\s*[-*]\s+(.*)$/.exec(line)
        if (li) {
          const sent = firstSentence(stripMd(li[1]))
          if (sent && !picked.includes(sent)) picked.push(sent)
          if (picked.length >= 4) break
        }
      }
      return picked
    }
    highlights = fromBullets()
    if (!highlights.length) {
      // intro-paragraph fallback: prose right after the H1, joined into
      // paragraphs first (README hard-wraps mid-sentence), then first sentences
      const prose = []
      let seenH1 = false
      let para = []
      const flushPara = () => {
        if (!para.length) return
        const text = stripMd(para.join(' '))
        para = []
        if (!text) return
        for (const s of text.split(/(?<=[.!?])\s+/)) {
          const sent = firstSentence(s)
          // sanity gate: real lead sentences start capitalised/digit, carry no
          // parentheticals (markdown-link remnants) and read complete
          if (/^[A-Z0-9]/.test(sent) && !/[()]/.test(sent) && sent.length >= 15 && !prose.includes(sent)) prose.push(sent)
          if (prose.length >= 3) return
        }
      }
      for (const line of lines) {
        if (/^#\s+/.test(line)) { flushPara(); seenH1 = true; continue }
        if (!seenH1) continue
        if (/^#{2,}\s+/.test(line)) { flushPara(); break }
        if (/^!\[/.test(line)) continue // skip image directives
        if (/^>|^\||^-{3,}|^\s*[-*]\s/.test(line)) { flushPara(); continue }
        if (line.trim() === '') { flushPara(); continue }
        para.push(line.trim())
        if (prose.length >= 3) break
      }
      flushPara()
      highlights = prose
    }
  }

  gallery[id] = { screens, highlights }
  console.log(`sync: ${id} -> ${screens.length} screen(s), ${highlights.length} highlight(s)`)
}

// prune stale copies of apps no longer in the catalog
const appsDir = join(pub, 'img', 'apps')
if (existsSync(appsDir)) {
  for (const d of readdirSync(appsDir)) {
    if (!ids.includes(d)) rmSync(join(appsDir, d), { recursive: true, force: true })
  }
}

mkdirSync(join(pub, 'data'), { recursive: true })
writeFileSync(join(pub, 'data', 'gallery.json'), JSON.stringify(gallery, null, 2) + '\n')
console.log(`sync: wrote public/data/gallery.json (${Object.keys(gallery).length} apps)`)
