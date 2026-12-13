'use strict'

// The shared bundle also serves sites with other search engines. Keep their
// vendor files and the duplicate stylesheet out of the published manuals.
module.exports.register = function () {
  this.once('uiLoaded', ({ uiCatalog }) => {
    const assets = uiCatalog.findByType('asset')
    const css = assets.find(file => file.path === 'css/site.css')
    for (const file of assets) {
      if (!/^(?:css|js)\/vendor\/(?:lunr|docsearch)\.(?:css|js)$/.test(file.path)) continue
      if (css && file.path.endsWith('.css')) {
        // Only strip a verbatim copy of the complete vendor stylesheet.
        css.contents = Buffer.from(css.contents.toString().replace(file.contents.toString(), ''))
      }
      uiCatalog.removeFile(file)
    }
  })
}
