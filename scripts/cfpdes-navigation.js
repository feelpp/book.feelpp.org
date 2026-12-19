'use strict'

// @feelpp/antora-extensions appends these tag lists to the authored menu.
// Run afterwards, before Antora resolves breadcrumbs and pagination.
const tagLists = new Set(['Manuals', 'Benchmarks', 'Cases'])

module.exports.register = function () {
  this.once('navigationBuilt', ({ contentCatalog, navigationCatalog }) => {
    const gallery = contentCatalog.resolvePage('latest@toolboxes:cfpdes:index.adoc')
    if (!gallery) return

    for (const section of navigationCatalog.getNavigation('toolboxes', 'latest')) {
      for (const item of section.items || []) {
        if (item.url !== gallery.pub.url) continue
        // Older Toolbox revisions still rely on the tag lists.
        const grouped = item.items?.some(group =>
          !group.url && group.content === 'Reference' && group.items?.length)
        if (grouped) item.items = item.items.filter(group => group.url || !tagLists.has(group.content))
      }
    }
  })
}
