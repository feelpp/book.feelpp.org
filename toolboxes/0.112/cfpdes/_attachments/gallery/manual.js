// Make a plain-text column heading visible alongside its value at phone widths.
// Keep the original cells and header semantics. Leave numeric result matrices tabular.
for (const table of document.querySelectorAll('article.doc table.tableblock')) {
  const heads = [...(table.tHead?.rows[0]?.cells || [])]
  if (
    !table.tBodies.length ||
    table.tHead?.rows.length !== 1 ||
    heads.length < 2
  )
    continue
  if (heads.length > 4 && !table.matches('.study-runs')) continue
  if (
    heads.some(
      (el) => el.colSpan > 1 || el.querySelector('.stem, .stemblock, img'),
    )
  )
    continue
  const rows = [...table.tBodies[0].rows]
  if (
    rows.some(
      (r) =>
        r.cells.length !== heads.length ||
        [...r.cells].some((c) => c.rowSpan !== 1),
    )
  )
    continue
  if (
    !table.matches('.config-map') &&
    !rows.some((r) => r.querySelector('code') || r.innerText.length > 70)
  )
    continue
  if (!table.matches('.config-map')) {
    table.classList.add('stackable')
    for (const row of rows)
      [...row.cells].forEach((el, i) => {
        if (i > 0) el.dataset.label = heads[i].textContent.trim()
      })
  }
  table.setAttribute('role', 'table')
  for (const row of table.rows) {
    row.setAttribute('role', 'row')
    for (const cell of row.cells)
      cell.setAttribute(
        'role',
        cell.nodeName === 'TH' ? 'columnheader' : 'cell',
      )
  }
}
