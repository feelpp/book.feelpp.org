for (const root of document.querySelectorAll('.study-cards')) {
  const toolbar = root.querySelector('.controls')
  const query = toolbar.querySelector('input')
  const filter = toolbar.querySelector('select')
  const count = toolbar.querySelector('output')
  const entries = Array.from(root.querySelectorAll('.tile'))
  const words = (s) =>
    window
      .toolboxName(s)
      .replace(/[^a-z0-9]+/g, ' ')
      .trim()
  function refresh() {
    const terms = words(query.value).split(' ')
    let n = 0
    for (const tile of entries) {
      const match = words(tile.innerText + ' ' + tile.dataset.search)
      tile.hidden = !(
        terms.every((term) => match.includes(term)) &&
        (!filter.value || tile.dataset.group.split(' ').includes(filter.value))
      )
      if (!tile.hidden) n++
    }
    count.textContent = n + ' of ' + entries.length + ' studies'
    root.querySelector('.empty').hidden = n > 0
  }
  for (const opt of [...filter.options])
    if (
      opt.value &&
      !entries.some((el) => el.dataset.group.split(' ').includes(opt.value))
    )
      opt.remove()
  toolbar.hidden = false
  toolbar.addEventListener('input', refresh)
  toolbar.addEventListener('reset', () => setTimeout(refresh))
  toolbar.addEventListener('submit', (e) => e.preventDefault())
  window.addEventListener('pageshow', refresh)
  refresh()
}
