'use strict'

const { posix } = require('node:path')

// Archived user guides link to the current user page. Resolve those links before
// registering the alias so rebuilding an archive does not rewrite its articles.
module.exports.register = function () {
  this.once('pagesComposed', ({ contentCatalog }) => {
    const source = 'user:using:toolboxes/solid.adoc'
    const page = contentCatalog.resolvePage(source)
    const target = contentCatalog.resolvePage('toolboxes:csm:solid.adoc')
    if (!page || !target || page === target) throw new Error('Cannot resolve the Solid command redirect')
    contentCatalog.removeFile(page)
    const alias = contentCatalog.registerPageAlias(source, target)

    // Antora's static redirect drops the query and fragment of saved examples.
    this.once('redirectsProduced', () => {
      if (!alias.out) return
      const href = posix.relative(posix.dirname(alias.pub.url), target.pub.url)
      alias.contents = Buffer.from(`<!DOCTYPE html>
<html lang="en">
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<meta name="robots" content="noindex">
<link rel="canonical" href="${target.pub.canonicalUrl || href}">
<title>Solid Mechanics Command Reference</title>
<p>The <a id="solid-command" href="${href}">Solid command reference</a> has moved to the Toolboxes Manual.</p>
<script>location.replace(document.getElementById('solid-command').href + location.search + location.hash)</script>
</html>
`)
    })
  })
}
