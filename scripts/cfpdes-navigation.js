'use strict'

// @feelpp/antora-extensions appends these tag lists to the authored menu.
// Run afterwards, before Antora resolves breadcrumbs and pagination.
const tagLists = new Set(['Manuals', 'Benchmarks', 'Cases'])

module.exports.register = function () {
  this.once('navigationBuilt', ({ contentCatalog, navigationCatalog }) => {
    for (const { version } of contentCatalog.getComponent('toolboxes').versions) {
      const cfpdes = contentCatalog.resolvePage(`${version}@toolboxes:cfpdes:index.adoc`)?.pub.url
      const cfd = contentCatalog.resolvePage(`${version}@toolboxes:cfd:index.adoc`)?.pub.url
      if (!cfpdes && !cfd) continue

      for (const section of navigationCatalog.getNavigation('toolboxes', version) || []) {
        for (const item of section.items || []) {
          if (!item.url || (item.url !== cfpdes && item.url !== cfd)) continue
          // Older Toolbox revisions still rely on the tag lists.
          const reference = item.items?.find(group =>
            !group.url && group.content === 'Reference' && group.items?.length)
          if (!reference) continue

          // CFPDE has a complete curated menu. CFD still uses generated case
          // and benchmark lists, including the pipe and cyclone.
          if (item.url === cfpdes) {
            item.items = item.items.filter(group => group.url || !tagLists.has(group.content))
          } else {
            const links = new Set(reference.items.map(entry => entry.url).filter(Boolean))
            item.items = item.items.filter(group => {
              if (group.url || group.content !== 'Manuals' || !group.items) return true
              group.items = group.items.filter(entry => !links.has(entry.url))
              return group.items.length > 0
            })
          }
        }
      }
    }
  })
}
