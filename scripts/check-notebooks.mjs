import assert from 'node:assert/strict'
import { existsSync, readdirSync, readFileSync } from 'node:fs'
import { join } from 'node:path'

function notebooks (root) {
  if (!existsSync(root)) return []
  return readdirSync(root, { recursive: true }).filter(file => file.endsWith('.ipynb')).sort()
}

export function checkNotebooks (site) {
  // Compare relative paths so that a notebook exported under the wrong module fails.
  let count = 0
  function check (pages, dest) {
    const expected = readdirSync(pages, { recursive: true })
      .filter(file => file.endsWith('.adoc') && /^:page-jupyter:/m.test(readFileSync(join(pages, file), 'utf8')))
      .map(file => file.replace(/\.adoc$/, '.ipynb')).sort()
    const attachments = join(site, dest, '_attachments')
    assert.deepEqual(notebooks(attachments), expected, `Unexpected notebook set in ${dest}`)
    for (const file of expected) {
      const path = join(attachments, file)
      const { cells } = JSON.parse(readFileSync(path, 'utf8'))
      assert(Array.isArray(cells) && cells.length, `Empty notebook in ${path}`)
      assert.doesNotMatch(JSON.stringify(cells), /Unresolved directive/, `Broken include in ${path}`)
      count++
    }
  }

  check('docs/user/modules/python/pages', 'user/latest/python')
  // Only the full playbook includes the MOR manual.
  if (existsSync(join(site, 'mor/latest'))) check('docs/mor/modules/ROOT/pages', 'mor/latest')
  assert.deepEqual(notebooks(join(site, 'math/_attachments')), [], 'Math inherited notebooks from another manual')
  console.log(`Verified ${count} notebooks against their source pages`)
}
