// SPDX-License-Identifier: GPL-3.0-only
// SubFM-1 hub — Nuxt 4 static-export configuration.
//
// DEPLOY FACT: GitHub Pages serves this site under a PROJECT PATH
// (https://subsubl.github.io/SubFM-1/), so every route and asset resolves
// under the '/SubFM-1/' prefix. Override locally with NUXT_APP_BASE_URL.
//
// PIPELINE CONTRACT (unchanged tools, adapted locations only):
//   * site/catalog.json stays the repo-side catalog (tools/make_catalog.py
//     writes it, tools/validate_catalog.py validates it, catalog.yml commits
//     it) and is served at the STABLE URL /SubFM-1/catalog.json.
//   * The fw mirror step in .github/workflows/pages.yml keeps writing site/fw/.
//   * site/emu/** and site/flasher/** stay byte-intact; the merge script
//     alias-mounts the vendored flasher at /flasher-core/ so OUR shell can
//     own the /flasher/ URL without touching a vendored byte.
import { existsSync, readFileSync } from 'node:fs'
import { resolve } from 'node:path'

const repoRoot = resolve(import.meta.dirname, '..')
const baseUrl = process.env.NUXT_APP_BASE_URL || '/SubFM-1/'

function readJsonSafe(p: string): unknown {
  try {
    return existsSync(p) ? JSON.parse(readFileSync(p, 'utf8')) : null
  } catch {
    return null
  }
}

// Template-driven app shells: one route per catalog entry, DERIVED from the
// catalog — never hand-made per app (pays off the automation-debt card).
// The catalog.yml bot + the Pages workflow_run trigger regenerate on every
// catalog change, so new releases appear automatically.
function catalogAppIds(): string[] {
  const cat = readJsonSafe(resolve(repoRoot, 'site', 'catalog.json')) as { firmwares?: { id?: string }[] } | null
  const ids = Array.isArray(cat?.firmwares) ? cat.firmwares.map((f) => f?.id).filter((id): id is string => typeof id === 'string' && !!id) : []
  return ids
}

// BUILD-TIME SNAPSHOT: the runtime fetch (useCatalog.loadCatalog) cannot run
// during `nuxt generate` prerendering, so the committed catalog + synced
// gallery ride along in the payload as the SSR source; the client then
// re-fetches at runtime for freshness (behind the scenes — R2). Both paths
// validate through the same structural checker.
const snapshot = {
  catalog: readJsonSafe(resolve(repoRoot, 'site', 'catalog.json')),
  gallery: readJsonSafe(resolve(webPublic(), 'data', 'gallery.json')) ?? {},
}

function webPublic(): string {
  return resolve(import.meta.dirname, 'public')
}

export default defineNuxtConfig({
  compatibilityDate: '2026-12-24',
  devtools: { enabled: false },
  modules: ['@nuxtjs/tailwindcss'],
  srcDir: 'app/',

  runtimeConfig: {
    public: {
      snapshot,
    },
  },

  app: {
    baseURL: baseUrl,
    head: {
      htmlAttrs: { lang: 'en' },
      meta: [
        { name: 'viewport', content: 'width=device-width, initial-scale=1' },
        { name: 'theme-color', content: '#0a0918' },
        { property: 'og:site_name', content: 'SubFM-1' },
        { property: 'og:type', content: 'website' },
      ],
      link: [
        // Carried from the hand-made site: same mark, same prefix discipline.
        { rel: 'icon', type: 'image/svg+xml', href: `${baseUrl}img/logo.svg` },
      ],
    },
  },

  css: ['~/assets/css/main.css'],

  nitro: {
    prerender: {
      crawlLinks: false,
      failOnError: true,
      routes: [
        '/',
        '/flasher/',
        '/play/',
        '/rescue/',
        ...catalogAppIds().map((id) => `/app/${id}/`),
      ],
    },
  },

  typescript: { strict: true, typeCheck: false },
})
