'use strict'

const { test } = require('node:test')
const assert = require('node:assert/strict')
const { EventEmitter } = require('node:events')
const manuals = require('./manuals')
const catalog = require('../../docs/user/modules/ROOT/partials/solver-release.json')

function generator () {
  const events = new EventEmitter()
  manuals.register.call(events)
  return events
}

test('share the solver release and source revision across the current manuals', () => {
  const live = ['user', 'dev', 'mor', 'toolboxes'].map(name => ({ name, version: 'latest' }))
  live.push({ name: 'home', version: '' }, { name: 'math', version: '' })
  const unrelated = { name: 'data', version: '' }
  generator().emit('contentAggregated', { contentAggregate: [...live, unrelated] })
  for (const manual of live) {
    const attrs = manual.asciidoc.attributes
    assert.equal(attrs['feelpp-release'], catalog.release)
    assert.equal(attrs['feelpp-version'], catalog.release.slice(1))
    assert.equal(attrs['feelpp-git-tag'], process.env.FEELPP_SOURCE_REF ?? 'develop')
    if (manual.name !== 'user') assert.equal(attrs['fpp-package'], undefined)
  }
  assert.equal(unrelated.asciidoc, undefined)
})

test('pin current sources independently of the release and the archives', () => {
  const saved = process.env.FEELPP_SOURCE_REF
  const pin = 'a'.repeat(40)
  try {
    process.env.FEELPP_SOURCE_REF = pin
    const live = { name: 'toolboxes', version: 'latest', asciidoc: { attributes: { 'feelpp-git-tag': 'develop' } } }
    const archive = { name: 'user', version: '0.110' }
    generator().emit('contentAggregated', { contentAggregate: [live, archive] })
    assert.equal(live.asciidoc.attributes['feelpp-git-tag'], pin)
    assert.equal(live.asciidoc.attributes['feelpp-release'], catalog.release)
    assert.deepEqual(archive.asciidoc.attributes, { 'feelpp-git-tag': 'develop' })
  } finally {
    if (saved === undefined) delete process.env.FEELPP_SOURCE_REF
    else process.env.FEELPP_SOURCE_REF = saved
  }
  for (const ref of ['HEAD', 'main', 'abc1234', '']) {
    assert.throws(() => manuals.sourceRef(ref), /FEELPP_SOURCE_REF/)
  }
})

test('supply installation details to the current user guide and retain its other attributes', () => {
  const current = { name: 'user', version: 'latest', asciidoc: { attributes: { y: 'yes' } } }
  generator().emit('contentAggregated', { contentAggregate: [current] })
  const attrs = current.asciidoc.attributes
  assert.equal(attrs.y, 'yes')
  assert.equal(attrs['fpp-package'], catalog.profiles.noble.package)
  assert.equal(attrs['fpp-launcher-package'], 'feelpp-cli==0.1.0')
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

test('use the recorded solver registry for all manuals in a frozen edition', () => {
  const file = {
    path: 'modules/ROOT/partials/solver-release.json',
    contents: Buffer.from(JSON.stringify(catalog))
  }
  const user = { name: 'user', version: '0.112', files: [file] }
  const manuals112 = ['dev', 'mor', 'toolboxes'].map(name => ({ name, version: '0.112' }))
  generator().emit('contentAggregated', { contentAggregate: [user, ...manuals112] })
  for (const manual of [user, ...manuals112]) {
    assert.equal(manual.asciidoc.attributes['feelpp-git-tag'], catalog.commit)
    assert.equal(manual.asciidoc.attributes['feelpp-command-ref'], catalog.command_ref)
    assert.equal(manual.asciidoc.attributes['feelpp-release'], catalog.release)
  }
  assert.equal(user.asciidoc.attributes['fpp-launcher-package'], catalog.launcher.package)
  assert.equal(manuals.notebookSourceRef('v0.112'), catalog.commit)
  assert.throws(() => manuals.notebookSourceRef('v9.9'), /does not match/)
})

test('pin only archived toolbox, FMU and mesh exporter command includes', () => {
  const base = 'include::{uri-github-feelpp-raw}/{feelpp-git-tag}/'
  const commands = ['toolboxes/solid/solid', 'feelpp/tools/fmi/fmu', 'feelpp/tools/mesh/exporter']
    .map(path => base + path + '.adoc[]').join('\n')
  const other = '\n' + base + 'feelpp/tools/mesh/other.adoc[]'
  const source = commands + other
  const pinned = commands.replaceAll('{feelpp-git-tag}', '11fc3d2e60dc1b39369b4b59e6a83fb9b5c3ae28') + other
  const page = (component, version) => ({ src: { component, version }, contents: Buffer.from(source) })
  const archive = [page('toolboxes-old', 'latest'), page('user', '0.109'), page('toolboxes', '0.110')]
  const live = [page('user', 'latest'), page('toolboxes', 'latest'), page('cases', '0.110')]
  generator().emit('contentClassified', { contentCatalog: { getPages: () => [...archive, ...live] } })
  for (const item of archive) assert.equal(item.contents.toString(), pinned)
  for (const item of live) assert.equal(item.contents.toString(), source)
})
