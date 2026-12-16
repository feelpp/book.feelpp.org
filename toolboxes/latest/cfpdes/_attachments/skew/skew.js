// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only
import { runs } from './runs.js'
import { plot, sample } from './profile.js'

const $ = (id) => document.getElementById(id)
const pretty = (n) => String(Number(n.toPrecision(5)))
const names = {
  galerkin: 'Galerkin',
  supg: 'SUPG',
  shock: 'SUPG + shock capturing',
}
const palette = [
  '#440154',
  '#482878',
  '#3e4989',
  '#31688e',
  '#26828e',
  '#1f9e89',
  '#35b779',
  '#6ece58',
  '#b5de2b',
  '#fde725',
]
const keys = ['a', 'b']
const views = {}
const sceneUrl = (run) =>
  'https://girder.math.unistra.fr/api/v1/file/' + run.file + '/download'
let task, curves, fields

function check(ok) {
  if (!ok) throw new Error('Invalid comparison data')
}

async function profile(name, signal) {
  const response = await fetch(name + '.csv', { signal })
  check(response.ok)
  const rows = (await response.text())
    .trim()
    .split('\n')
    .slice(1)
    .map((s) => s.split(',').map(Number))
  check(
    rows.length > 1 &&
      rows[0][0] === 0 &&
      rows.at(-1)[0] === 1 &&
      rows.every(
        ([y, u], i) => Number.isFinite(u) && (!i || y > rows[i - 1][0])
      )
  )
  return rows
}

// Authenticate the small, standard VTK.js scene before parsing its one triangular surface.
async function surface(run, signal) {
  const [{ unzipSync, strFromU8 }, response] = await Promise.all([
    import('../populations/vtk-modules.js'),
    fetch(sceneUrl(run), { signal, credentials: 'omit' }),
  ])
  check(response.ok)
  const data = new Uint8Array(await response.arrayBuffer())
  check(data.length === run.bytes)
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', data))
  check(
    Array.from(hash, (b) => b.toString(16).padStart(2, '0')).join('') ===
      run.digest
  )
  let budget = 1024 * 1024
  const files = unzipSync(data, {
    filter: (f) => (budget -= f.originalSize) >= 0,
  })
  const meta = JSON.parse(strFromU8(files['surface/index.json']))
  function array(desc, type) {
    check(desc.dataType === type.name && desc.ref.encode === 'LittleEndian')
    const bytes = files['surface/data/' + desc.ref.id]
    check(bytes.byteLength === desc.size * 4)
    return new type(bytes.slice().buffer)
  }
  const xyz = array(meta.points, Float32Array)
  const cells = array(meta.polys, Int32Array)
  const field = meta.pointData.arrays[0].data
  check(field.name === 'Solution')
  const u = array(field, Float32Array)
  check(
    u.length * 3 === xyz.length &&
      u.every(Number.isFinite) &&
      xyz.every(Number.isFinite)
  )
  check(
    !(cells.length % 4) &&
      cells.every((value, i) =>
        i % 4 ? value >= 0 && value < u.length : value === 3
      )
  )
  const tri = cells.filter((_, i) => i % 4)
  let inside = 0,
    outside = 0
  u.forEach((value, i) => {
    const x = xyz[3 * i],
      y = xyz[3 * i + 1]
    if (x > 0 && x < 1 && y > 0 && y < 1) {
      inside++
      if (value < -1e-6 || value > 1 + 1e-6) outside++
    }
  })
  return {
    xyz,
    tri,
    u,
    inside,
    outside,
    bounds: [Math.min(...u), Math.max(...u)],
  }
}

function probe() {
  const y = Number($('y').value) / 1000
  $('position').value = y.toFixed(3)
  $('y').setAttribute('aria-valuetext', 'y = ' + y.toFixed(3))
  document.querySelector('main').style.setProperty('--probe', 100 * y + '%')
  if (!curves) return
  plot($('chart'), curves, y)
  keys.forEach((key, i) => {
    $(key + '-read').value =
      $(key + '-title').textContent + '   u = ' + pretty(sample(curves[i], y))
  })
}

function paint() {
  if (!fields) return
  const [a, b] = fields
  const full = $('full').checked
  const limits = full
    ? [Math.min(a.bounds[0], b.bounds[0]), Math.max(a.bounds[1], b.bounds[1])]
    : [0, 1]
  fields.forEach(({ u, bounds, inside, outside }, i) => {
    const key = keys[i]
    views[key].paint(u, bounds, limits, $('edges').checked)
    $(key + '-range').textContent = 'Range ' + bounds.map(pretty).join(' to ')
    $(key + '-count').textContent =
      outside + ' of ' + inside + ' interior nodes outside [0, 1]'
    $(key + '-scale').hidden = false
    $(key + '-labels').style.visibility = 'visible'
  })
  $('status').textContent = full
    ? 'Both maps use the full range of the two fields.'
    : 'Both maps use 0 to 1. The profiles and extrema retain all values.'
}

async function load() {
  task?.abort()
  const { signal } = (task = new AbortController())
  curves = fields = null
  $('chart').width = $('chart').width
  $('status').className = ''
  $('status').textContent = 'Loading the two steady fields…'
  const methods = $('methods').value.split(',')
  const ids = methods.map((method) => 'skew-' + method + $('grid').value)
  keys.forEach((key, i) => {
    $(key + '-title').textContent = names[methods[i]]
    $(key + '-file').href = sceneUrl(runs[ids[i]])
    $(key).style.visibility = 'hidden'
    $(key + '-scale').hidden = true
    $(key + '-labels').style.visibility = 'hidden'
    for (const suffix of ['range', 'count', 'read'])
      $(key + '-' + suffix).textContent = ''
  })
  try {
    const rows = await Promise.all(ids.map((id) => profile(id, signal)))
    if (signal.aborted) return
    curves = rows
    probe()
    const [{ fieldView }, a, b] = await Promise.all([
      import('../phase/plot.js'),
      ...ids.map((id) => surface(runs[id], signal)),
    ])
    if (signal.aborted) return
    for (const key of ['xyz', 'tri'])
      check(
        a[key].length === b[key].length &&
          a[key].every((v, i) => v === b[key][i])
      )
    fields = [a, b]
    keys.forEach((key) => {
      $(key).style.visibility = 'visible'
      views[key] ||= fieldView(key, palette)
      views[key].init(a.xyz, a.tri)
      views[key].camera(false, 0, 0)
    })
    paint()
  } catch {
    if (signal.aborted) return
    fields = null
    $('status').className = 'error'
    $('status').textContent = curves
      ? 'The 3D viewer or a verified scene is unavailable. The profiles below use the local CSV files.'
      : 'Profiles unavailable. Download the scenes or the measurements below.'
  }
}

for (const key of ['methods', 'grid']) $(key).onchange = load
for (const key of ['edges', 'full']) $(key).onchange = paint
$('y').oninput = probe
$('reset').onclick = () => {
  $('methods').selectedIndex = 0
  $('grid').value = ''
  $('full').checked = $('edges').checked = false
  $('y').value = 700
  load()
}
const main = document.querySelector('main')
const frame = window.frameElement
new ResizeObserver(() => {
  if (frame)
    frame.style.height =
      Math.ceil(main.getBoundingClientRect().height) + 2 + 'px'
  if (fields) Object.values(views).forEach((view) => view.resize())
  probe()
}).observe(main)
load()
