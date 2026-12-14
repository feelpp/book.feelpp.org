'use strict'

const { test } = require('node:test')
const assert = require('node:assert/strict')
const { EventEmitter } = require('node:events')
const manuals = require('./manuals')
const catalog = require('./release.json')

function generator () {
  const events = new EventEmitter()
  manuals.register.call(events)
  return events
}

test('supply the current user guide only and retain its other attributes', () => {
  const current = { name: 'user', version: 'latest', asciidoc: { attributes: { y: 'yes' } } }
  const old = { name: 'user', version: '0.110' }
  const other = { name: 'toolboxes', version: 'latest' }
  generator().emit('contentAggregated', { contentAggregate: [old, other, current] })
  assert.equal(old.asciidoc, undefined)
  assert.equal(other.asciidoc, undefined)
  const attrs = current.asciidoc.attributes
  assert.equal(attrs.y, 'yes')
  assert.equal(attrs['fpp-release'], catalog.release)
  assert.equal(attrs['fpp-solid-directory'], catalog.examples['solid cantilever'].directory)
  assert.equal(attrs['fpp-solid-parent'], 'toolboxes/solid')
  assert.equal(attrs['fpp-solid-noble-options'], '--solid.pc-type=lu')
  for (const [name, profile] of Object.entries(catalog.profiles)) {
    assert.equal(attrs['fpp-' + name + '-image-ref'], catalog.registry + '@' + profile.digest)
    assert.equal(attrs['fpp-' + name + '-download-gb'], (profile.bytes / 1e9).toFixed(1))
    const transport = profile.sif_tag ? 'oras://' : 'docker://'
    assert.equal(attrs['fpp-' + name + '-uri'], transport + catalog.registry + ':' + (profile.sif_tag || profile.docker))
  }
})

test('pin only the archived toolbox command includes', () => {
  const base = 'include::{uri-github-feelpp-raw}/{feelpp-git-tag}/'
  const source = base + 'toolboxes/solid/solid.adoc[]\n' + base + 'feelpp/tools/fmu/fmu.adoc[]'
  const pinned = source.replace('{feelpp-git-tag}', '11fc3d2e60dc1b39369b4b59e6a83fb9b5c3ae28')
  const page = (component, version) => ({ src: { component, version }, contents: Buffer.from(source) })
  const archive = [page('toolboxes-old', 'latest'), page('user', '0.109'), page('toolboxes', '0.110')]
  const live = [page('user', 'latest'), page('toolboxes', 'latest'), page('cases', '0.110')]
  generator().emit('contentClassified', { contentCatalog: { getPages: () => [...archive, ...live] } })
  for (const item of archive) assert.equal(item.contents.toString(), pinned)
  for (const item of live) assert.equal(item.contents.toString(), source)
})
