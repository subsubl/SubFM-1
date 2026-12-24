// SPDX-License-Identifier: GPL-3.0-only
// assemble-site.mjs — build the FINAL Pages artifact from three sources:
//   1. web/.output/public   (nuxt generate static export)
//   2. site/emu/**          (vendored fm1-emu — copied BYTE-INTACT to out/emu/)
//   3. site/flasher/**      (vendored m-flasher — copied BYTE-INTACT to
//                            out/flasher-core/; the alias mount lets OUR shell
//                            own the /flasher/ URL while the vendored page keeps
//                            its one-level-deep relative fetches working:
//                            lib/catalog.js -> ../../catalog.json resolves to
//                            /SubFM-1/catalog.json from BOTH depths)
//   plus site/catalog.json (STABLE URL contract), site/data (attribution
//   fixtures), site/fw (deploy-time mirror, when present) and .nojekyll.
// After copying, every vendored byte is RE-HASHED against its source and the
// run fails closed on any mismatch — the byte-intact law is enforced here, at
// assembly time, not just asserted in the PR.
// Usage: node scripts/assemble-site.mjs [outDir]   (default: web/dist-site)
import { createHash } from 'node:crypto'
import { cpSync, existsSync, mkdirSync, readFileSync, readdirSync, rmSync, statSync, writeFileSync } from 'node:fs'
import { join, dirname, relative } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const webRoot = join(here, '..')
const repoRoot = join(webRoot, '..')
const arg = process.argv[2]
const out = arg ? (arg.startsWith('/') ? arg : join(webRoot, arg)) : join(webRoot, 'dist-site')

function sha256File(p) {
  return createHash('sha256').update(readFileSync(p)).digest('hex')
}

function walk(dir, base = dir, acc = []) {
  for (const e of readdirSync(dir)) {
    const full = join(dir, e)
    if (statSync(full).isDirectory()) walk(full, base, acc)
    else acc.push(full)
  }
  return acc
}

// ---- locate the nuxt export ----
const exportDir = join(webRoot, '.output', 'public')
if (!existsSync(join(exportDir, 'index.html'))) {
  console.error(`assemble: MISSING nuxt export (${exportDir}/index.html). Run \`pnpm generate\` first.`)
  process.exit(1)
}

rmSync(out, { recursive: true, force: true })
mkdirSync(out, { recursive: true })

// 1. static export -> artifact root
cpSync(exportDir, out, { recursive: true })
console.log(`assemble: nuxt export -> ${relative(repoRoot, out)}/`)

// 2+3. vendored mounts, byte-intact, with re-hash verification
const vendors = [
  { src: join(repoRoot, 'site', 'emu'), dest: join(out, 'emu'), label: 'fm1-emu (site/emu)' },
  { src: join(repoRoot, 'site', 'flasher'), dest: join(out, 'flasher-core'), label: 'm-flasher (site/flasher -> flasher-core)' },
]
let verified = 0
for (const v of vendors) {
  if (!existsSync(v.src)) {
    console.error(`assemble: MISSING vendored source ${v.src}`)
    process.exit(1)
  }
  cpSync(v.src, v.dest, { recursive: true })
  const srcFiles = walk(v.src).map((f) => relative(v.src, f)).sort()
  for (const rel of srcFiles) {
    const a = sha256File(join(v.src, rel))
    const b = sha256File(join(v.dest, rel))
    if (a !== b) {
      console.error(`assemble: BYTE MISMATCH in ${v.label}: ${rel} (${a} != ${b}) — refusing to ship`)
      process.exit(1)
    }
    verified++
  }
  console.log(`assemble: ${v.label} -> ${relative(repoRoot, v.dest)}/ (${srcFiles.length} files, sha256-verified)`)
}

// 4. stable-URL catalog + attribution fixtures + mirror (when present)
const catalogSrc = join(repoRoot, 'site', 'catalog.json')
if (!existsSync(catalogSrc)) {
  console.error('assemble: MISSING site/catalog.json (pipeline contract)')
  process.exit(1)
}
cpSync(catalogSrc, join(out, 'catalog.json'))
console.log('assemble: site/catalog.json -> catalog.json (STABLE URL /SubFM-1/catalog.json)')

const dataSrc = join(repoRoot, 'site', 'data')
if (existsSync(dataSrc)) {
  cpSync(dataSrc, join(out, 'data'), { recursive: true })
  console.log('assemble: site/data -> data/ (attribution fixtures, NOTICE.md travels)')
}

const fwSrc = join(repoRoot, 'site', 'fw')
if (existsSync(fwSrc)) {
  cpSync(fwSrc, join(out, 'fw'), { recursive: true })
  console.log('assemble: site/fw -> fw/ (deploy-time mirror)')
} else {
  console.log('assemble: no site/fw mirror locally (workflow creates it before upload)')
}

// 5. .nojekyll — the export ships _nuxt/ (underscore) dirs; Pages never Jekylls
writeFileSync(join(out, '.nojekyll'), '')
console.log('assemble: .nojekyll written')

console.log(`assemble: OK — ${verified} vendored bytes verified identical; artifact at ${out}`)
