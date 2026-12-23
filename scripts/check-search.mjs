import assert from 'node:assert/strict'
import { readFileSync, readdirSync, statSync } from 'node:fs'
import { join } from 'node:path'
import { gunzipSync } from 'node:zlib'
import { checkNotebooks } from './check-notebooks.mjs'
import { commands } from './toolbox-commands.js'
import { sourceRef } from './containers/manuals.js'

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

// Inspect what Pagefind actually indexed, including builds with archived editions.
const pages = fragments.map(name => {
  const data = gunzipSync(readFileSync(join(index, 'fragment', name))).toString()
  const prefix = 'pagefind_dcd'
  assert(data.startsWith(prefix), 'Unsupported Pagefind fragment format')
  const { url, meta, content, filters } = JSON.parse(data.slice(prefix.length))
  return { url, title: meta.title, content, filters }
})
// The unversioned home component replaced feelpp. Its old Atlas page still has a public URL.
const atlas = pages.find(page => page.url === '/home/infra/atlas.html')
assert.deepEqual(atlas?.filters.release, ['current'], 'Missing current Atlas guide')
for (const page of pages.filter(page => page.url.startsWith('/feelpp/'))) {
  assert.deepEqual(page.filters.release, ['archive'], `Retired component in current search: ${page.url}`)
}
const read = path => readFileSync(join(site, path), 'utf8')
const solver = JSON.parse(readFileSync(new URL('../docs/user/modules/ROOT/partials/solver-release.json', import.meta.url)))
const release = solver.release
const ref = sourceRef()
const indexed = url => {
  const page = pages.find(page => page.url === url)
  assert(page, `Missing Pagefind entry for ${url}`)
  return page.content
}

// Keep the first simulation and the shared field views reachable in both books.
const startPage = read('/user/latest/install/start.html')
for (const path of [
  'csm/cantilever',
  'csm/NAFEMS-le10',
  'csm/pendulum2D',
  'csm/pendulum3D',
  'electric/quarterturn',
  'heat/thermo2d',
  'thermoelectric/joule-heating',
  'heatfluid/naturalconvection',
]) {
  const url = '/toolboxes/latest/' + path + '/index.html'
  assert(startPage.includes('../../..' + url), 'Missing first simulation link to ' + path)
  assert(indexed(url).length, 'Empty field study in Pagefind: ' + path)
  const html = read(url)
  const trail = html.match(/<nav class="breadcrumbs"[^>]*>([\s\S]*?)<\/nav>/)?.[1]
  assert.match(trail, /href="\.\.\/index\.html">[^<]+<\/a><\/li>\s*<li>Field studies<\/li>/,
    'Missing gallery breadcrumb on ' + path)
  assert.equal(html.match(/class="xref attachment study-view"/g)?.length, path === 'csm/cantilever' ? 2 : 1,
    'Missing or duplicate viewer link on ' + path)
}

const study = '/toolboxes/latest/cfpdes/cahn-hilliard/index.html'
const studyHtml = read(study)

// The book can still aggregate a Toolbox revision with a flat CFPDE menu.
const menu = studyHtml.match(/<nav class="nav-menu">([\s\S]*?)<\/nav>/)?.[1]
assert(menu, 'Missing Toolbox navigation')
if (menu.includes('>Nonlinear problems<')) {
  const gallery = new URL('../', 'https://docs.feelpp.org' + study)
  const links = [...menu.matchAll(/<a class="nav-link" href="([^"]+)"/g)]
    .map(([, href]) => new URL(href, gallery.origin + study).href)
    .filter(url => url.startsWith(gallery.href))
  assert.equal(new Set(links).size, links.length, 'Duplicate CFPDE navigation links')
  const trail = studyHtml.match(/<nav class="breadcrumbs"[^>]*>([\s\S]*?)<\/nav>/)?.[1]
  assert.match(trail, /href="\.\.\/index\.html">Coefficient Form PDEs [^<]+<\/a><\/li>\s*<li>Nonlinear problems<\/li>/,
    'Cahn–Hilliard must link back to its gallery through the correct subject')
}

// An older Toolbox may still expose only the generated tag lists.
const fluid = '/toolboxes/latest/cfd/manual.html'
const fluidHtml = read(fluid)
const fluidTrail = fluidHtml.match(/<nav class="breadcrumbs"[^>]*>([\s\S]*?)<\/nav>/)?.[1]
if (fluidHtml.includes('id="time-settings"')) {
  assert.match(fluidTrail, /href="index\.html">Computational Fluid Mechanics<\/a><\/li>\s*<li>Reference<\/li>/,
    'The Fluid manual must link back to its gallery')
  const fluidLinks = [...menu.matchAll(/<a class="nav-link" href="([^"]+)"/g)]
    .map(([, href]) => new URL(href, 'https://docs.feelpp.org' + study).pathname)
    .filter(path => path.startsWith('/toolboxes/latest/cfd/'))
  assert.equal(new Set(fluidLinks).size, fluidLinks.length, 'Duplicate CFD navigation links')
  for (const name of ['theory', 'manual', 'theory-turbulence', 'case-catalog', 'fluid', 'cyclone/index']) {
    assert(fluidLinks.includes('/toolboxes/latest/cfd/' + name + '.html'), 'Missing CFD navigation link to ' + name)
  }
}

// A build may still aggregate a Toolbox revision predating the bibliography.
const works = '/toolboxes/latest/cited-by.html'
if (pages.some(page => page.url === works) || studyHtml.includes('class="citation"')) {
  for (const url of [study, works]) {
    assert.match(indexed(url), /Acta Metallurgica/)
    assert.doesNotMatch(indexed(url), /↩|Return to citation|Occurrence 1/)
  }
  assert(read(works).includes('cfpdes/cahn-hilliard/index.html#cite-cahnHilliard1958-2"'), 'Missing repeated citation')
}
for (const asset of ['_/js/site.js', '_/css/site.css']) {
  assert(read(asset).includes('citation-preview'), `Missing citation previews in ${asset}`)
}
assert(!readdirSync(site, { recursive: true }).some(name => /(^|[/\\])references\.(csl|lock)\.json$/.test(name)),
  'The bibliography and key registry must stay out of public assets')

// Check what readers can actually find. A missing remote include can leave an empty code block.
for (const url of ['/dev/latest/tutorial/index.html', '/user/latest/using/toolboxes/index.html']) {
  const content = indexed(url)
  const expectedRef = url.startsWith('/user/') ? solver.commit : ref
  assert(content.includes(`Feel++ ${release.slice(1)}`) && content.includes(expectedRef), `Wrong release or source on ${url}`)
}
const compile = indexed('/user/latest/install/compile.html')
assert(compile.includes(`git clone --branch ${release} `) && compile.includes(`git checkout ${ref}`), 'Wrong source checkout')
assert.match(indexed('/dev/latest/reference/environment.html'), /laplacianoptions/)
const nonlinear = indexed('/math/fem/nonlinear.html')
assert.match(nonlinear, /auto Residual/)
assert.equal(nonlinear.match(/nlSolve\(/g)?.length, 1, 'Check the end of the residual excerpt in nlda.cpp')
const python = '/user/latest/python/pyfeelpptoolboxes/index.html'
assert.match(indexed(python), /def simulate\(toolbox/)
const implementation = `https://github.com/feelpp/feelpp/blob/${ref}/toolboxes/python/feelpp/toolboxes/core/__init__.py`
assert(read(python).includes(`href="${implementation}"`), 'Broken link to simulate()')
assert(read('/user/latest/python/_attachments/pyfeelpptoolboxes/index.ipynb').includes(implementation),
  'The notebook and the Python manual must link to the same implementation')
const thermalFin = read('/user/latest/python/_attachments/pyfeelppmor/reducedbasis.ipynb')
assert(thermalFin.includes(`/feelpp/feelpp/${ref}/mor/cases/thermal-fin/2d/thermal-fin.cfg`), 'Wrong thermal fin revision')
assert(thermalFin.includes('convertToPetscVec(Fq_[0][0])'), 'The stationary model needs a flat list of load vectors')
assert.doesNotMatch(thermalFin, /reducedbasis_timeOffline|feature\/pyrb|\.getSolutions(FE)?\(mu, k=/)

const links = path => {
  const article = read(path).match(/<article\b[^>]*>([\s\S]*?)<\/article>/)?.[1]
  assert(article, `Missing article on ${path}`)
  return new Set(Array.from(article.matchAll(/<a [^>]*href="([^"]+\.html(?:#[^"]*)?)"/g), match => {
    const url = new URL(match[1], `https://docs.feelpp.org${path}`)
    return url.pathname + url.hash
  }))
}
const guideUrls = ['/user/latest/using/toolboxes/index.html', '/user/latest/install/compile.html']
for (const url of guideUrls) {
  assert.match(indexed(url), /feelpp_toolbox_fsi_2d or feelpp_toolbox_fsi_3d/)
}
const guides = guideUrls.map(links)
const userMap = read('sitemap-user.xml')
const toolboxMap = read('sitemap-toolboxes.xml')
for (const { id, module, section } of commands) {
  const command = `/toolboxes/latest/${module}/${id}.html`
  const bookmark = `/user/latest/using/toolboxes/${id}.html`
  const manual = `/toolboxes/latest/${module}/manual.html` + (section ? '#' + section : '')
  for (const guide of guides) {
    assert(guide.has(command) && guide.has(manual) && !guide.has(bookmark), `Wrong guide links for ${id}`)
  }
  assert(links(command).has(manual), `Missing model manual link on ${command}`)
  const matches = pages.filter(page => page.url === command)
  assert.equal(matches.length, 1, `Expected one Pagefind entry for ${command}`)
  assert.match(matches[0].title, /Command Reference$/, `Untitled command: ${id}`)
  assert(!pages.some(page => page.url === bookmark), `Indexed redirect: ${bookmark}`)
  assert(toolboxMap.includes(command) && !userMap.includes(bookmark), `Incorrect sitemap for ${id}`)

  const redirect = read(bookmark)
  assert(redirect.includes('content="noindex"'), `Indexable redirect: ${bookmark}`)
  assert.match(redirect, /location\.replace\(.*location\.search.*location\.hash\)/, bookmark)
  const fallback = redirect.match(/<a [^>]*href="([^"]+)"/)?.[1]
  assert(fallback && new URL(fallback, `https://docs.feelpp.org${bookmark}`).pathname === command,
    `Missing fallback link to ${command}`)

  const html = read(command)
  assert(!/:manmanual:|:man-linkstyle:/.test(html), `Unprocessed manual header in ${command}`)
  for (const anchor of ['preamble', `_feelpp_toolbox_${id}1`, '_name', '_synopsis', '_description',
    '_options', '_examples', '_resources', '_see_also', '_copying']) {
    assert(html.includes(`id="${anchor}"`), `Missing bookmark: ${command}#${anchor}`)
  }
}

for (const [page, root] of [['home/index.html', '..'], ['user/latest/cpp/laplacian.html', '../../..']]) {
  const html = readFileSync(join(site, page), 'utf8')
  assert.match(html, /data-search="pagefind"/, `Pagefind is disabled on ${page}`)
  assert(html.includes(`data-site-root-path="${root}"`), `Incorrect search base on ${page}`)
  assert.match(html, /id="search-query"/, `Missing search box on ${page}`)
}
checkNotebooks(site)

const frozen = '/toolboxes/0.112/'
const hasEdition = pages.some(page => page.url === frozen + 'index.html')
const hasUserEdition = pages.some(page => page.url === '/user/0.112/install/start.html')
if (process.env.FEELPP_REQUIRE_EDITION === '0.112') {
  assert(hasEdition && hasUserEdition, 'Missing the published 0.112 edition')
}
if (hasEdition) {
  const study = frozen + 'cfpdes/cahn-hilliard/index.html'
  assert.match(indexed(study), /Acta Metallurgica/)
  assert.deepEqual(pages.find(page => page.url === study).filters.version, ['0.112'])
  assert.deepEqual(pages.find(page => page.url === study).filters.release, ['current'])
  assert.deepEqual(pages.find(page => page.url === study.replace('/0.112/', '/latest/')).filters.release, ['archive'])
  const bibliography = read(frozen + 'cited-by.html')
  assert(bibliography.includes('cfpdes/cahn-hilliard/index.html#cite-cahnHilliard1958-2'))
  assert(!bibliography.includes('/latest/cfpdes/cahn-hilliard/index.html#cite-'))
}
if (hasUserEdition) {
  assert(hasEdition, 'Frozen user guide must have the corresponding Toolboxes')
  const home = read('/home/index.html')
  const cards = [...home.matchAll(/<a class="page-card[^"]*" href="([^"]+)"/g)].map(match => match[1])
  assert.deepEqual(cards, ['user', 'dev', 'toolboxes', 'mor'].map(name => `../${name}/0.112/index.html`)
    .concat(['../data/index.html', '../math/index.html']), 'Expected six distinct manual start pages')
  for (const component of ['user', 'dev', 'toolboxes', 'mor']) {
    const current = `../${component}/0.112/index.html`
    const preview = `../${component}/latest/index.html`
    assert(home.includes(`href="${current}"`))
    assert(home.includes(`href="${preview}"`))
    assert.equal(cards.filter(url => url === current).length, 1)
    assert(!cards.includes(preview), `Duplicate version card for ${component}`)
  }
  assert.match(home, /href="\.\.\/mor\/0\.112\/index\.html">\s*<div class="page-card-illustration">\s*<i class="fa-solid fa-chart-line"><\/i>/,
    'Missing MOR gallery illustration')
  for (const version of ['0.112', 'latest']) {
    const gallery = read(`/toolboxes/${version}/index.html`)
    assert.match(gallery, /class="version-menu-toggle"/)
    for (const image of ['cfd', 'cfpdes', 'csm', 'electric', 'fsi', 'heat', 'heatfluid', 'hdg',
      'maxwell', 'multifluid', 'thermoelectric'].map(name => `../latest/_images/gallery/${name}.png`)) {
      const relative = version === 'latest' ? image.replace('../latest/', '') : image
      assert(gallery.includes(`src="${relative}"`), `Missing ${version} illustration ${relative}`)
    }
    for (const component of ['user', 'dev', 'mor', 'toolboxes']) {
      const start = pages.find(page => page.url === `/${component}/${version}/index.html`)
      assert.deepEqual(start?.filters.release, [version === '0.112' ? 'current' : 'archive'])
    }
  }
  for (const page of pages) {
    if (!/^\/(user|dev|mor|toolboxes)\/0\.112\//.test(page.url)) continue
    for (const block of read(page.url).matchAll(/<(?:article|nav class="nav-menu")[^>]*>([\s\S]*?)<\/(?:article|nav)>/g)) {
      for (const [, href] of block[1].matchAll(/<a [^>]*href="([^"]+)"/g)) {
        const path = new URL(href, 'https://docs.feelpp.org' + page.url).pathname
        assert(!(!href.startsWith('http') && /^\/(user|dev|mor|toolboxes)\/latest\//.test(path)),
          `Cross-edition link on ${page.url}: ${href}`)
      }
    }
  }
  const start = '/user/0.112/install/start.html'
  assert.match(indexed(start), /feelpp-cli==0\.1\.0/)
  assert(links(start).has('/toolboxes/0.112/csm/cantilever/index.html#solid-3d'))
  assert(read(start).includes('/toolboxes/0.112/csm/_attachments/cantilever/solid-cantilever.json'))
  assert.match(indexed('/dev/0.112/tutorial/index.html'), /11fc3d2e60dc1b39369b4b59e6a83fb9b5c3ae28/)
  const notebook = read('/user/0.112/python/_attachments/pyfeelpptoolboxes/index.ipynb')
  assert(notebook.includes('/feelpp/feelpp/blob/11fc3d2e60dc1b39369b4b59e6a83fb9b5c3ae28/'))
  const guide = links('/user/0.112/using/toolboxes/index.html')
  for (const { id, module } of commands) {
    const command = `/toolboxes/0.112/${module}/${id}.html`
    const bookmark = `/user/0.112/using/toolboxes/${id}.html`
    assert(guide.has(command), 'Wrong frozen command link: ' + command)
    const fallback = read(bookmark).match(/<a [^>]*href="([^"]+)"/)?.[1]
    assert(fallback && new URL(fallback, `https://docs.feelpp.org${bookmark}`).pathname === command)
    assert(!pages.some(page => page.url === bookmark))
    assert(indexed(command).length)
  }
}
console.log(`Verified Pagefind search for ${english.page_count} pages`)
