'use strict'

const assert = require('node:assert/strict')
const { EventEmitter } = require('node:events')
const path = require('node:path')
const test = require('node:test')
const classify = require('@antora/content-classifier')
const convert = require('@antora/document-converter')
const citations = require('@feelpp/asciidoctor-extensions/src/citations')
const citedBy = require('./cited-by')
require('@antora/logger').configureLogger()

function edition (version, { index = false, bibliography = false } = {}) {
  const files = []
  function add (name, text) {
    const file = 'modules/ROOT/' + name
    files.push({ path: file, src: { path: file, basename: path.basename(file), extname: path.extname(file) }, contents: Buffer.from(text) })
  }
  if (index) add('pages/cited-by.adoc', '= Cited works\n:page-cited-by:\n')
  if (bibliography) {
    add('partials/references.csl.json', JSON.stringify([{ id: 'paper', type: 'article-journal', title: 'A paper' }]))
    add('pages/study.adoc', '= Study\n\nSee cite:paper[].\n\nreferences::[]')
  } else add('pages/study.adoc', '= Earlier study')
  return { name: 'toolboxes', version, files }
}

function build (editions, version) {
  const context = new EventEmitter()
  citedBy.register.call(context)
  const config = { attributes: {}, extensions: [citations] }
  const catalog = classify({ site: {} }, editions, config)
  context.emit('contentClassified', { contentCatalog: catalog })
  convert(catalog, config)
  context.emit('documentsConverted', { contentCatalog: catalog })
  return catalog.resolvePage(version + '@toolboxes::cited-by.adoc')?.contents.toString()
}

test('a Toolbox revision before citations needs no index', () => {
  assert.equal(build([edition('latest')], 'latest'), undefined)
})

test('the current index links to the notice and passage alongside an older edition', () => {
  const html = build([edition('latest', { index: true, bibliography: true }), edition('0.110')], 'latest')
  assert.match(html, /Cited by 1 page/)
  assert.match(html, /study\.html#ref-paper"/)
  assert.match(html, /study\.html#cite-paper-1"/)
})

test('a bibliography without an index fails the build', () => {
  assert.throws(() => build([edition('latest', { bibliography: true })], 'latest'), /found 0/)
})

test('the frozen edition and latest cite their own study pages', () => {
  for (const version of ['latest', '0.112']) {
    const editions = [edition('latest', { index: true, bibliography: true }),
      edition('0.112', { index: true, bibliography: true })]
    const other = version === 'latest' ? '0.112' : 'latest'
    const html = build(editions, version)
    assert.match(html, /Cited by 1 page/)
    assert.match(html, /study\.html#cite-paper-1"/)
    assert.ok(!html.includes('/' + other + '/study.html'))
  }
})
