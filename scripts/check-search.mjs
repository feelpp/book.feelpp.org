import assert from 'node:assert/strict'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'

const site = process.argv[2] || 'build/site'
const index = join(site, 'pagefind')
const { languages } = JSON.parse(readFileSync(join(index, 'pagefind-entry.json'), 'utf8'))
const english = languages.en
assert(english?.page_count > 0, 'No searchable pages in the shared English index')

for (const name of ['pagefind.js', 'pagefind-worker.js', `pagefind.${english.hash}.pf_meta`, `wasm.${english.wasm}.pagefind`]) {
  assert(statSync(join(index, name)).size > 0, `Empty Pagefind asset: ${name}`)
}
for (const folder of ['filter', 'index']) {
  assert(readdirSync(join(index, folder)).length > 0, `Empty Pagefind directory: ${folder}`)
}

const fragments = readdirSync(join(index, 'fragment')).filter(name => name.endsWith('.pf_fragment'))
assert.equal(fragments.length, english.page_count, 'Incomplete Pagefind page fragments')

for (const [page, root] of [['home/index.html', '..'], ['user/latest/cpp/laplacian.html', '../../..']]) {
  const html = readFileSync(join(site, page), 'utf8')
  assert.match(html, /data-search="pagefind"/, `Pagefind is disabled on ${page}`)
  assert(html.includes(`data-site-root-path="${root}"`), `Incorrect search base on ${page}`)
  assert.match(html, /id="search-query"/, `Missing search box on ${page}`)
}
console.log(`Verified Pagefind search for ${english.page_count} pages`)
