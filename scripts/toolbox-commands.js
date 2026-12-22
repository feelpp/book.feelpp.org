'use strict'

const { posix } = require('node:path')

// One entry per command page. FSI has distinct executables for the two dimensions.
const commands = [
  { id: 'coefficientformpdes', module: 'cfpdes', label: 'Coefficient form PDEs' },
  { id: 'electric', module: 'electric', label: 'Electrostatics' },
  { id: 'fluid', module: 'cfd', label: 'Fluid dynamics' },
  { id: 'fsi', module: 'fsi', label: 'Fluid–structure interaction', executables: ['fsi_2d', 'fsi_3d'] },
  { id: 'hdg_coupledpoisson', module: 'hdg', label: 'HDG coupled Poisson', section: '_coupled_mixed_poisson' },
  { id: 'hdg_elasticity', module: 'hdg', label: 'HDG elasticity', section: '_mixed_elasticity' },
  { id: 'hdg_poisson', module: 'hdg', label: 'HDG Poisson', section: '_mixed_poisson' },
  { id: 'heat', module: 'heat', label: 'Heat transfer' },
  { id: 'heatfluid', module: 'heatfluid', label: 'Heat transfer in fluids' },
  { id: 'solid', module: 'csm', label: 'Solid mechanics' },
  { id: 'thermoelectric', module: 'thermoelectric', label: 'Thermoelectricity' }
]
module.exports.commands = commands

function modelEntry (version, { id, module, label, section, executables = [id] }) {
  const model = 'manual.adoc' + (section ? '#' + section : '')
  const links = executables.map(name => `xref:${version}@toolboxes:${module}:${id}.adoc[\`feelpp_toolbox_${name}\`]`)
  return `xref:${version}@toolboxes:${module}:${model}[${label}]:: ${links.join(' or ')}`
}

function redirect (alias, target, id) {
  // Static aliases from Antora lose the query and fragment of saved examples.
  const href = posix.relative(posix.dirname(alias.pub.url), target.pub.url)
  return Buffer.from(`<!DOCTYPE html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<link rel="canonical" href="${target.pub.canonicalUrl || href}">
<title>feelpp_toolbox_${id} command reference</title>
<p>The <a id="command" href="${href}">feelpp_toolbox_${id} command reference</a> has moved to the Toolboxes Manual.</p>
<script>location.replace(document.getElementById('command').href + location.search + location.hash)</script>
</html>
`)
}

module.exports.register = function () {
  const routes = []
  this.once('contentClassified', ({ contentCatalog }) => {
    for (const { version } of contentCatalog.getComponent('user').versions) {
      // Older archived manuals predate the versioned solver registry and
      // keep their original command pages.
      if (!contentCatalog.getById({
        component: 'user', version, module: 'ROOT', family: 'partial',
        relative: 'solver-release.json'
      })) continue
      if (!contentCatalog.getComponentVersion('toolboxes', version)) continue
      const add = (family, relative, text) => contentCatalog.addFile({
        path: `modules/using/${family}s/${relative}`,
        src: { component: 'user', version, module: 'using', family, relative },
        contents: Buffer.from(text)
      })

      add('partial', 'toolbox-commands.adoc', commands.map(command => modelEntry(version, command)).join('\n\n'))
      add('partial', 'toolbox-navigation.adoc', commands.map(({ module, id, label }) =>
        `*** xref:${version}@toolboxes:${module}:${id}.adoc[${label}]`).join('\n'))

      // Only editions that publish the matching Toolboxes component get
      // generated aliases; legacy command pages keep their original content.
      for (const { id, module, label } of commands) {
        const target = contentCatalog.resolvePage(`${version}@toolboxes:${module}:${id}.adoc`)
        if (!target?.out) throw new Error(`Missing Toolboxes command reference for ${version} ${id}`)
        const page = add('page', `toolboxes/${id}.adoc`, `= ${label}\n:page-noindex:\n`)
        routes.push({ id, page, target, version })
      }
    }
  })

  this.once('pagesComposed', ({ contentCatalog }) => {
    for (const route of routes) {
      contentCatalog.removeFile(route.page)
      route.alias = contentCatalog.registerPageAlias(`${route.version}@user:using:${route.page.src.relative}`, route.target)
    }
  })

  this.once('redirectsProduced', () => {
    for (const { alias, target, id } of routes) {
      if (alias.out) alias.contents = redirect(alias, target, id)
    }
  })
}
