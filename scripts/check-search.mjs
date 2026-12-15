import assert from 'node:assert/strict'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { gunzipSync } from 'node:zlib'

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

// The current Solid command has one search result. Older editions keep their own URLs.
const command = '/toolboxes/latest/csm/solid.html'
const bookmark = '/user/latest/using/toolboxes/solid.html'
const urls = fragments.map(name => {
  const data = gunzipSync(readFileSync(join(index, 'fragment', name))).toString()
  const prefix = 'pagefind_dcd'
  assert(data.startsWith(prefix), 'Unsupported Pagefind fragment format')
  return JSON.parse(data.slice(prefix.length)).url
})
assert.equal(urls.filter(url => url === command).length, 1, 'Expected one Solid command reference')
assert(!urls.includes(bookmark), 'The old Solid URL should only redirect')

const redirect = readFileSync(join(site, bookmark), 'utf8')
assert(redirect.includes('content="noindex"'), 'The old Solid URL must stay out of web search')
assert(redirect.includes('location.replace('), 'Missing Solid redirect')
const fallback = redirect.match(/<a [^>]*href="([^"]+)"/)?.[1]
assert(fallback && new URL(fallback, `https://docs.feelpp.org${bookmark}`).pathname === command,
  'Missing fallback link to the Solid command reference')
const solid = readFileSync(join(site, command), 'utf8')
for (const id of ['preamble', '_feelpp_toolbox_solid1', '_name', '_synopsis', '_description',
  '_options', '_examples', '_resources', '_see_also', '_copying']) {
  assert(solid.includes(`id="${id}"`), `Missing Solid bookmark: #${id}`)
}

for (const [page, root] of [['home/index.html', '..'], ['user/latest/cpp/laplacian.html', '../../..']]) {
  const html = readFileSync(join(site, page), 'utf8')
  assert.match(html, /data-search="pagefind"/, `Pagefind is disabled on ${page}`)
  assert(html.includes(`data-site-root-path="${root}"`), `Incorrect search base on ${page}`)
  assert.match(html, /id="search-query"/, `Missing search box on ${page}`)
}
console.log(`Verified Pagefind search for ${english.page_count} pages`)
