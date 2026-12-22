'use strict'

const { posix } = require('node:path')
const release = require('../../docs/user/modules/ROOT/partials/solver-release.json')
const developmentRef = 'develop'
const releasePartial = 'modules/ROOT/partials/solver-release.json'

// The standalone notebook collector also reads this setting.
function sourceRef (ref = process.env.FEELPP_SOURCE_REF ?? developmentRef) {
  if (ref !== developmentRef && !/^[0-9a-f]{40}$/.test(ref)) {
    throw new Error('FEELPP_SOURCE_REF must be develop or a full Feel++ commit SHA')
  }
  return ref
}
module.exports.sourceRef = sourceRef

// The collector runs from the selected content ref, including its registry.
module.exports.notebookSourceRef = function (origin = process.env.ANTORA_ORIGIN_REFNAME) {
  if (/^v\d+\.\d+$/.test(origin || '')) {
    if (!release.release.startsWith(origin + '.')) throw new Error('Solver registry does not match ' + origin)
    return release.commit
  }
  return sourceRef()
}

// This commit contains the exact CLI text previously published in the archives.
// Keep it independent of the catalog for the current manual.
const archivedRef = '11fc3d2e60dc1b39369b4b59e6a83fb9b5c3ae28'
const commandInclude = /^include::\{uri-github-feelpp-raw\}\/\{feelpp-git-tag\}\/(?:toolboxes\/[\w-]+\/[\w-]+|feelpp\/tools\/(?:fmi\/fmu|mesh\/exporter))\.adoc\[\]/gm

function archivedManual (name, version) {
  return name === 'toolboxes-old' ||
    (['user', 'toolboxes'].includes(name) && ['0.109', '0.110'].includes(version))
}

function installAttributes (release) {
  const example = release.examples['solid cantilever']
  const attrs = {
    'fpp-solid-config': example.config,
    'fpp-solid-program': example.program,
    'fpp-solid-noble-options': example.native_options.noble.join(' '),
    'fpp-solid-parent': posix.dirname(example.directory),
    'fpp-solid-directory': example.directory,
    'fpp-launcher-package': release.launcher.package,
    'fpp-launcher-ref': release.launcher.source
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
    // The user manual stores the registry in its versioned content so an
    // archived edition always uses its recorded solver and container profiles.
    const snapshots = new Map()
    for (const manual of contentAggregate) {
      if (manual.name !== 'user' || manual.version === 'latest') continue
      const file = manual.files?.find(file => file.path === releasePartial)
      if (file) {
        const snapshot = JSON.parse(file.contents.toString())
        if (!snapshot.release.startsWith('v' + manual.version + '.')) {
          throw new Error('Solver registry does not match edition ' + manual.version)
        }
        snapshots.set(manual.version, snapshot)
      }
    }
    for (const manual of contentAggregate) {
      const { name, version } = manual
      const archived = archivedManual(name, version)
      const current = (version === 'latest' && ['user', 'dev', 'mor', 'toolboxes'].includes(name)) ||
        (!version && ['home', 'math'].includes(name))
      const snapshot = snapshots.get(version)
      const frozen = snapshot && ['user', 'dev', 'mor', 'toolboxes'].includes(name)
      if (!current && !archived && !frozen) continue
      const config = (manual.asciidoc ||= {})
      const attrs = (config.attributes ||= {})
      // Preserve the old playbook default for non-CLI includes in the archives.
      if (archived) {
        attrs['feelpp-git-tag'] = developmentRef
        continue
      }
      const selected = snapshot || release
      const solverRef = frozen ? selected.commit : name === 'toolboxes' && !process.env.FEELPP_SOURCE_REF
        ? attrs['feelpp-git-tag'] || sourceRef()
        : sourceRef()
      Object.assign(attrs, {
        'feelpp-release': selected.release,
        'feelpp-version': selected.release.slice(1),
        'feelpp-git-tag': solverRef,
        'feelpp-toolbox-source': selected.commit,
        'feelpp-command-ref': frozen ? selected.command_ref : process.env.FEELPP_SOURCE_REF || selected.command_ref
      })
      if (name === 'user') Object.assign(attrs, installAttributes(selected))
    }
  })

  this.once('contentClassified', ({ contentCatalog }) => {
    for (const page of contentCatalog.getPages()) {
      const { component, version } = page.src
      if (!archivedManual(component, version)) continue
      const source = page.contents.toString()
      const pinned = source.replace(commandInclude, line => line.replace('{feelpp-git-tag}', archivedRef))
      if (pinned !== source) page.contents = Buffer.from(pinned)
    }
  })
}
