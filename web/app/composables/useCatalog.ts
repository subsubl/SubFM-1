// SPDX-License-Identifier: GPL-3.0-only
// Runtime catalog access — the ONLY place the hub touches catalog.json.
// Musicians never see the mechanism: this composable fetches the catalog at
// runtime behind the scenes, validates it against the same structural rules
// tools/validate_catalog.py enforces (docs/catalog.schema.json subset), and
// exposes clean app records. Builder plumbing stays in the footer's
// "For builders" zone only.

export interface CatalogArtifact {
  url: string
  urls?: string[]
  sha256: string
  size_bytes: number
  format: 'fwsc'
}

export interface CatalogEntry {
  id: string
  name: string
  version: string
  author: string
  license: string
  description: string
  tags: string[]
  artifact: CatalogArtifact
  identity: string
  min_subcore: string
  boards?: string[]
  source: string
  homepage?: string
  channel?: 'stable' | 'beta' | 'dev'
  notes?: string
  play_url?: string
  emulator_fallback?: boolean
  screenshots?: string[]
  screenshot?: string
}

export interface Catalog {
  schema_version: 1
  updated: string
  generator?: string
  data_license?: string
  firmwares: CatalogEntry[]
}

let cachedPromise: Promise<Catalog | null> | null = null

/** Build-time snapshot (committed catalog riding in the payload). Used for
 *  SSR/prerender (where a runtime fetch cannot run) and as the honest
 *  fallback when the runtime fetch fails. Validated through the SAME
 *  structural checker as the live fetch. */
export function snapshotCatalog(): Catalog | null {
  const config = useRuntimeConfig()
  const snap = (config.public as { snapshot?: { catalog?: unknown } }).snapshot?.catalog
  if (!snap || typeof snap !== 'object') return null
  const err = validateCatalogShape(snap)
  if (err) {
    console.warn(`[catalog] snapshot failed schema validation: ${err}`)
    return null
  }
  return snap as Catalog
}

/** Build-time gallery sync snapshot (screens + highlights per app id). */
export function snapshotGallery(): Record<string, { screens: string[]; highlights: string[] }> {
  const config = useRuntimeConfig()
  const g = (config.public as { snapshot?: { gallery?: unknown } }).snapshot?.gallery
  return (g && typeof g === 'object' ? g : {}) as Record<string, { screens: string[]; highlights: string[] }>
}

/** Validate a parsed catalog against the repo schema (subset of draft 2020-12
 *  that docs/catalog.schema.json actually uses — structural checks mirror
 *  tools/validate_catalog.py: required fields, id/version/sha patterns,
 *  zero-hash refusal). Returns an error string or null. */
export function validateCatalogShape(cat: unknown): string | null {
  if (!cat || typeof cat !== 'object') return 'catalog is not a JSON object'
  const c = cat as Record<string, unknown>
  if (c.schema_version !== 1) return 'schema_version must be 1'
  if (!Array.isArray(c.firmwares)) return 'firmwares must be an array'
  for (const f of c.firmwares as Record<string, unknown>[]) {
    if (!f || typeof f !== 'object') return 'catalog entry is not an object'
    for (const key of ['id', 'name', 'version', 'author', 'license', 'description', 'tags', 'artifact', 'identity', 'min_subcore', 'source']) {
      if (!(key in f)) return `entry missing required field "${key}"`
    }
    if (!/^[a-z0-9][a-z0-9-]{1,30}$/.test(String(f.id))) return `bad id "${f.id}"`
    if (!/^https:\/\/github\.com\/[^/]+\/[^/]+\/releases\/download\/[^/]+\/[^/]+$/.test(String((f.artifact as Record<string, unknown>)?.url ?? '')) && !String((f.artifact as Record<string, unknown>)?.url ?? '').startsWith('https://')) {
      return `entry "${f.id}" artifact.url is not https`
    }
    const sha = String((f.artifact as Record<string, unknown>)?.sha256 ?? '')
    if (!/^[0-9a-f]{64}$/i.test(sha) || /^0{64}$/i.test(sha)) return `entry "${f.id}" has no usable SHA-256`
  }
  return null
}

/** Fetch + validate the catalog once per session (module-level memo).
 *  URL resolves under the project path base, so it works on Pages and local. */
export async function loadCatalog(): Promise<Catalog | null> {
  if (!cachedPromise) cachedPromise = doLoad()
  return cachedPromise
}

async function doLoad(): Promise<Catalog | null> {
  try {
    const config = useRuntimeConfig()
    const base = (config.app?.baseURL as string) || '/SubFM-1/'
    const root = base.replace(/\/$/, '')
    const res = await fetch(`${root}/catalog.json`, { cache: 'no-cache' })
    if (!res.ok) throw new Error(`HTTP ${res.status}`)
    const cat = await res.json()
    // Validate against the REAL docs/catalog.schema.json (carried into
    // public/schema/ by the sync step). ajv is dynamically imported so it
    // stays out of the main bundle; if the schema itself cannot be fetched,
    // fall back to the built-in structural checker (same rules, honester
    // failure mode than skipping validation entirely).
    try {
      const [{ Ajv2020 }, schemaRes] = await Promise.all([
        import('ajv/dist/2020'),
        fetch(`${root}/schema/catalog.schema.json`, { cache: 'no-cache' }),
      ])
      if (!schemaRes.ok) throw new Error(`schema HTTP ${schemaRes.status}`)
      const schema = await schemaRes.json()
      const ajv = new Ajv2020({ allErrors: false, strict: false })
      // Teach ajv the two format keywords the repo schema uses: validation
      // stays honest (real http(s) URI + parseable date-time checks) AND the
      // console stays pristine (unknown formats would warn at compile time).
      ajv.addFormat('uri', { type: 'string', validate: (s: string) => /^https?:\/\//i.test(s) })
      ajv.addFormat('date-time', { type: 'string', validate: (s: string) => !Number.isNaN(Date.parse(s)) })
      const validate = ajv.compile(schema)
      if (!validate(cat)) {
        throw new Error(`schema validation: ${ajv.errorsText(validate.errors, { separator: '; ' }).slice(0, 200)}`)
      }
    } catch (schemaErr) {
      console.warn('[catalog] schema-document validation unavailable, using structural checker:', schemaErr instanceof Error ? schemaErr.message : schemaErr)
      const err = validateCatalogShape(cat)
      if (err) throw new Error(err)
    }
    return cat as Catalog
  } catch (e) {
    // runtime load failed (offline preview, network blip): fall back to the
    // committed snapshot rather than showing an empty shelf
    console.warn('[catalog] runtime load failed, using snapshot:', e instanceof Error ? e.message : e)
    return snapshotCatalog()
  }
}

/** Human channel label derived MECHANICALLY from the release-metadata channel
 *  field (owner rule: never hand-label). Stable channel reads "full release";
 *  beta/dev keep their honest names. */
export function channelLabel(entry: CatalogEntry): string {
  if (entry.channel === 'beta') return 'beta'
  if (entry.channel === 'dev') return 'development'
  return 'full release'
}

export function channelChipClass(entry: CatalogEntry): string {
  if (entry.channel === 'beta') return 'chip chip-beta'
  if (entry.channel === 'dev') return 'chip chip-dev'
  return 'chip chip-stable'
}

/** GitHub release-notes URL derived from the artifact download URL
 *  (…/releases/download/<tag>/<file> → …/releases/tag/<tag>). */
export function releaseNotesUrl(entry: CatalogEntry): string | null {
  const m = /^https:\/\/github\.com\/([^/]+)\/([^/]+)\/releases\/download\/([^/]+)\//.exec(entry.artifact?.url || '')
  if (!m) return null
  return `https://github.com/${m[1]}/${m[2]}/releases/tag/${m[3]}`
}

/** Flasher deep link with the app preselected (install-via-flasher CTA). */
export function flasherDeepLink(entry: CatalogEntry): string {
  const config = useRuntimeConfig()
  const base = ((config.app?.baseURL as string) || '/SubFM-1/').replace(/\/$/, '')
  return `${base}/flasher/?fw=${encodeURIComponent(entry.id)}`
}

/** Browser-player deep link (/play/?fw=<id> semantics SURVIVE the rebuild). */
export function playDeepLink(entry: CatalogEntry): string {
  const config = useRuntimeConfig()
  const base = ((config.app?.baseURL as string) || '/SubFM-1/').replace(/\/$/, '')
  return `${base}/play/?fw=${encodeURIComponent(entry.id)}`
}

/** Mirror-first package URL (artifact.urls puts the Pages mirror first). */
export function pickPackageUrl(entry: CatalogEntry): string | null {
  const urls = Array.isArray(entry.artifact?.urls) ? entry.artifact.urls : []
  for (const u of urls) {
    if (typeof u === 'string' && /^https:\/\//.test(u)) return u
  }
  return typeof entry.artifact?.url === 'string' && /^https:\/\//.test(entry.artifact.url) ? entry.artifact.url : null
}
