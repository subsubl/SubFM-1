// SPDX-License-Identifier: GPL-3.0-only
// serve-merged.mjs — local end-to-end preview of the ASSEMBLED artifact,
// rooted exactly like GitHub Pages: every URL lives under the /SubFM-1/
// project-path prefix (the CRITICAL DEPLOY FACT). Walk http://localhost:PORT/
// SubFM-1/ ... and the site behaves as it will in production.
//   node scripts/serve-merged.mjs [port]     (default 8377; run `pnpm assemble` first)
import { createServer } from 'node:http'
import { existsSync, readFileSync, statSync } from 'node:fs'
import { join, dirname, normalize, sep } from 'node:path'
import { fileURLToPath } from 'node:url'

const here = dirname(fileURLToPath(import.meta.url))
const root = join(here, '..', 'dist-site')
const port = Number(process.argv[2] || process.env.PORT || 8377)
const PREFIX = '/SubFM-1'

if (!existsSync(join(root, 'index.html'))) {
  console.error(`serve: ${root}/index.html missing — run \`pnpm generate && pnpm assemble\` first`)
  process.exit(1)
}

const MIME = {
  '.html': 'text/html; charset=utf-8',
  '.js': 'text/javascript; charset=utf-8',
  '.mjs': 'text/javascript; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.jpg': 'image/jpeg',
  '.jpeg': 'image/jpeg',
  '.gif': 'image/gif',
  '.webp': 'image/webp',
  '.ico': 'image/x-icon',
  '.woff2': 'font/woff2',
  '.woff': 'font/woff',
  '.wasm': 'application/wasm',
  '.txt': 'text/plain; charset=utf-8',
  '.md': 'text/markdown; charset=utf-8',
  '.tsv': 'text/tab-separated-values; charset=utf-8',
  '.boot': 'application/octet-stream',
  '.fwsc': 'application/octet-stream',
  '.glb': 'model/gltf-binary',
}

const server = createServer((req, res) => {
  let path = decodeURIComponent((req.url || '/').split('?')[0])
  // strip the project-path prefix; anything outside it is a 404 (like Pages)
  if (!path.startsWith(PREFIX)) {
    res.writeHead(404, { 'content-type': 'text/plain' })
    res.end(`outside the ${PREFIX}/ project path`)
    return
  }
  let rel = path.slice(PREFIX.length) || '/'
  // containment: never escape the artifact root
  rel = normalize(rel).split(sep).join('/')
  if (rel.includes('..')) {
    res.writeHead(403, { 'content-type': 'text/plain' })
    res.end('forbidden')
    return
  }
  let file = join(root, rel)
  try {
    if (statSync(file).isDirectory()) file = join(file, 'index.html')
  } catch {
    // fall through to 404 below
  }
  if (!existsSync(file) || !statSync(file).isFile()) {
    res.writeHead(404, { 'content-type': 'text/html; charset=utf-8' })
    res.end(`<!doctype html><meta charset="utf-8"><title>404 — SubFM-1</title><p>Nothing at <code>${path}</code>. <a href="${PREFIX}/">Back to the hub</a></p>`)
    return
  }
  const ext = (file.match(/\.[a-z0-9]+$/i) || [''])[0].toLowerCase()
  res.writeHead(200, {
    'content-type': MIME[ext] || 'application/octet-stream',
    'cache-control': 'no-store',
  })
  res.end(readFileSync(file))
})

server.listen(port, () => {
  console.log(`serve: http://localhost:${port}${PREFIX}/  (artifact: ${root})`)
})
