'use strict'

const citedBy = require('@feelpp/antora-extensions/src/cited-by')

// Toolbox revisions before the first bibliography have no index page.
// As soon as either file exists, let the extension enforce a single index.
module.exports.register = function () {
  this.once('contentClassified', ({ contentCatalog }) => {
    const index = contentCatalog.resolvePage('toolboxes::cited-by.adoc')
    const bibliography = contentCatalog.resolveResource('toolboxes::partial$references.csl.json')
    if (index || bibliography) citedBy.register.call(this)
  })
}
