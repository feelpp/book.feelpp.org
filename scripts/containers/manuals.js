'use strict'

const { posix } = require('node:path')
const release = require('./release.json')

// This commit contains the exact CLI text previously published in the archives.
// Keep it independent of the catalog for the current manual.
const archivedRef = '11fc3d2e60dc1b39369b4b59e6a83fb9b5c3ae28'
const commandInclude = /^include::\{uri-github-feelpp-raw\}\/\{feelpp-git-tag\}\/toolboxes\/[\w-]+\/[\w-]+\.adoc\[\]/gm

function installAttributes () {
  const example = release.examples['solid cantilever']
  const attrs = {
    'fpp-release': release.release,
    'fpp-version': release.release.slice(1),
    'fpp-solid-config': example.config,
    'fpp-solid-program': example.program,
    'fpp-solid-noble-options': example.native_options.noble.join(' '),
    'fpp-solid-parent': posix.dirname(example.directory),
    'fpp-solid-directory': example.directory
  }
  for (const [name, profile] of Object.entries(release.profiles)) {
    const prefix = 'fpp-' + name + '-'
    const image = release.registry + ':' + profile.docker
    attrs[prefix + 'image'] = image
    attrs[prefix + 'image-ref'] = release.registry + '@' + profile.digest
    attrs[prefix + 'download-gb'] = (profile.bytes / 1e9).toFixed(1)
    attrs[prefix + 'sif'] = profile.sif
    attrs[prefix + 'uri'] = profile.sif_tag
      ? 'oras://' + release.registry + ':' + profile.sif_tag
      : 'docker://' + image
    attrs[prefix + 'commit'] = profile.commit
    attrs[prefix + 'short'] = profile.commit.slice(0, 7)
    if (profile.apt) attrs[prefix + 'apt'] = profile.apt
  }
  const packages = new Set(example.profiles.map(name => release.profiles[name].package))
  if (packages.size !== 1 || packages.has(undefined)) throw new Error('Review distribution-specific APT versions')
  attrs['fpp-package'] = [...packages][0]
  return attrs
}

module.exports.register = function () {
  this.once('contentAggregated', ({ contentAggregate }) => {
    const manual = contentAggregate.find(item => item.name === 'user' && item.version === 'latest')
    if (!manual) return
    const config = (manual.asciidoc ||= {})
    Object.assign((config.attributes ||= {}), installAttributes())
  })

  this.once('contentClassified', ({ contentCatalog }) => {
    for (const page of contentCatalog.getPages()) {
      const { component, version } = page.src
      if (component !== 'toolboxes-old' &&
          !(['user', 'toolboxes'].includes(component) && ['0.109', '0.110'].includes(version))) continue
      const source = page.contents.toString()
      const pinned = source.replace(commandInclude, line => line.replace('{feelpp-git-tag}', archivedRef))
      if (pinned !== source) page.contents = Buffer.from(pinned)
    }
  })
}
