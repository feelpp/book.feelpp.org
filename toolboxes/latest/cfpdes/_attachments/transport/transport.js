// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only
import { unzipSync, strFromU8 } from '../populations/vtk-modules.js'
import { fieldView } from '../phase/plot.js'
import { layers } from '../phase/layers.js'
import { drawChart } from './chart.js'
import { runs } from './runs.js'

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
const names = ['left', 'right']
const pretty = (n) => String(Number(n.toPrecision(5)))
const $ = (id) => document.getElementById(id)
if (window.top !== window.self) {
  document.documentElement.classList.add('embed')
  // Only an embedding page of the same origin exposes its iframe element.
  const iframe = window.frameElement
  if (iframe)
    new ResizeObserver(() => {
      iframe.style.height =
        Math.ceil(
          document.querySelector('main').getBoundingClientRect().height
        ) +
        2 +
        'px'
    }).observe(document.querySelector('main'))
}
const time = $('time')
const views = []
let idx = 0,
  model,
  playing = 0,
  request
function check(ok) {
  if (!ok) throw new Error('Invalid Taylor–Green series')
}

// Both renderers use a unit box. All labels and downloads use physical model coordinates.
async function read(id, signal) {
  const run = runs[id]
  const url =
    'https://girder.math.unistra.fr/api/v1/file/' + run.file + '/download'
  const response = await fetch(url, { signal, credentials: 'omit' })
  check(response.ok)
  const data = new Uint8Array(await response.arrayBuffer())
  check(data.length === run.bytes)
  const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', data))
  check(
    [...hash].map((b) => b.toString(16).padStart(2, '0')).join('') ===
      run.digest
  )
  let budget = 48 * 1024 * 1024
  const files = unzipSync(data, {
    filter: (f) => (budget -= f.originalSize) >= 0,
  })
  const meta = JSON.parse(strFromU8(files['meta.json']))
  const { history, nodes, cells, dimension } = meta

  check(
    nodes > 0 &&
      cells > 0 &&
      dimension === Number(id[7]) &&
      history.length === (id.endsWith('fine') ? 5 : 51)
  )
  check(
    history.every(
      (row, i) =>
        row.length === 7 &&
        row.every(Number.isFinite) &&
        Math.abs(row[0] - i / 20) < 1e-8
    )
  )
  const xyz = new Float32Array(files['xyz.f32'].buffer)
  const indices = new Uint32Array(files['cells.u32'].buffer)
  const fields = new Float32Array(files['fields.f32'].buffer)
  check(
    xyz.length === 3 * nodes &&
      indices.length === (dimension + 1) * cells &&
      indices.every((i) => i < nodes)
  )
  check(
    fields.length === nodes * history.length && fields.every(Number.isFinite)
  )
  check(xyz.every((v) => Number.isFinite(v) && Math.abs(v) <= 1))
  for (let i = 0; i < xyz.length; i++)
    xyz[i] = dimension === 2 && i % 3 === 2 ? 0 : (xyz[i] + 1) / 2
  return {
    id,
    nodes,
    cells,
    history,
    xyz,
    indices,
    fields,
    grid: dimension === 3 ? layers(xyz, indices) : null,
  }
}

function frame(index) {
  if (!model) return
  const last = model.series[0].length - 1
  idx = Math.max(0, Math.min(last, index))
  time.value = idx
  const stamp = 't = ' + pretty(model.series[0][idx][0])
  $('timestamp').textContent = stamp
  time.setAttribute('aria-valuetext', stamp)
  $('counter').textContent = 'Frame ' + (idx + 1) + ' / ' + (last + 1)
  $('first').disabled = $('prev').disabled = idx === 0
  $('last').disabled = $('next').disabled = idx === last
  const pair = model.series.map((rows) => rows[idx])
  const limits = $('contrast').checked
    ? [
        Math.min(0, ...pair.map((r) => r[5])),
        Math.max(...pair.map((r) => r[6])),
      ]
    : [-0.005, 1]
  for (const [j, view] of views.entries()) {
    const { nodes, fields } = model.runs[j]
    const row = pair[j]
    $(names[j] + '-mass').textContent = row[2].toFixed(2) + '%'
    view.paint(
      fields.subarray(idx * nodes, (idx + 1) * nodes),
      row.slice(5, 7),
      limits,
      $('mesh').getAttribute('aria-pressed') === 'true'
    )
  }
  drawChart($('chart'), model.series, idx, Number($('quantity').value), seek)
}
function pause() {
  clearInterval(playing)
  playing = 0
  $('play').textContent = 'Play'
}
function play() {
  pause()
  if (idx === model.series[0].length - 1) frame(0)
  $('play').textContent = 'Pause'
  playing = setInterval(() => {
    frame(idx + 1)
    if (idx === model.series[0].length - 1) pause()
  }, 1000 / Number($('speed').value))
}
function seek(next) {
  pause()
  frame(next)
}
$('play').onclick = () => (playing ? pause() : play())
$('speed').onchange = () => {
  if (playing) play()
}
$('first').onclick = () => seek(0)
$('last').onclick = () => seek(model.series[0].length - 1)
$('next').onclick = () => seek(idx + 1)
$('prev').onclick = () => seek(idx - 1)
time.oninput = () => seek(time.valueAsNumber)
$('contrast').onchange = () => frame(idx)
$('mesh').onclick = () => {
  const mesh = $('mesh')
  mesh.setAttribute(
    'aria-pressed',
    String(mesh.getAttribute('aria-pressed') !== 'true')
  )
  frame(idx)
}
document.addEventListener('visibilitychange', () => {
  if (document.hidden) pause()
})
new ResizeObserver(() => {
  if (!model) return
  for (const view of views) view.resize()
  frame(idx)
}).observe($('chart'))

function geometry(rebuild = true) {
  if (!model) return
  const cube = model.volume && $('mode').value === 'cube'
  const slice = $('depth').valueAsNumber
  const denom = Number($('depth').max)
  $('level').textContent = 'z = ' + pretty((2 * slice) / denom - 1)
  $('rotation').hidden = !cube
  for (const [j, view] of views.entries()) {
    const { xyz, indices, grid } = model.runs[j]
    // The mesh check compares layers at equal z on the 24- and 36-cell grids.
    const height = grid
      ? grid.heights[(slice * (grid.heights.length - 1)) / denom]
      : 0
    view.camera(cube, height, $('azimuth').valueAsNumber)
    if (rebuild) view.init(xyz, grid ? grid.section(height, cube) : indices)
  }
  frame(idx)
}

function choose(id) {
  const checkMesh = id === 'check'
  const dim = id === '2' ? 2 : 3
  const labels = checkMesh
    ? ['24³ grid', '36³ grid']
    : names.map((n) => 'Pe = ' + $(n + '-pe').value)
  const ids = checkMesh
    ? ['taylor-3d-pe30', 'taylor-3d-pe30-fine']
    : names.map((n) => 'taylor-' + dim + 'd-pe' + $(n + '-pe').value)
  return { checkMesh, dim, ids, labels }
}

async function load(reset = false) {
  pause()
  request?.abort()
  const controller = (request = new AbortController())
  const { checkMesh, dim, ids, labels } = choose($('dataset').value)
  const previous = model?.runs || []
  model = null
  $('status').hidden = false
  $('status').textContent = 'Reading the saved fields…'
  $('display').hidden = true
  try {
    const runs = await Promise.all(
      ids.map(
        (id) => previous.find((d) => d.id === id) || read(id, controller.signal)
      )
    )
    if (controller.signal.aborted) return
    const count = checkMesh ? 5 : 51
    const series = runs.map((d) => d.history.slice(0, count))
    check(series[0].every((r, i) => r[0] === series[1][i][0]))
    const volume = dim === 3
    $('volume').hidden = !volume
    if (reset) {
      $('depth').max = checkMesh ? 12 : 24
      $('depth').value = checkMesh ? 6 : 12
      $('mode').value = 'cube'
      $('quantity').value = checkMesh ? 5 : 2
    }
    $('space').textContent = checkMesh
      ? 'Pe = 30 · shared layers'
      : runs[0].cells.toLocaleString('en-US') +
        (volume ? ' tetrahedra' : ' triangles')
    for (const [i, name] of names.entries()) {
      const tag = i ? 'B' : 'A'
      $(name + '-pe').hidden = checkMesh
      $(name + '-name').textContent =
        tag + ' · ' + (checkMesh ? labels[i] : 'Pe')
      $(name + '-csv').href = ids[i] + '.csv'
      $(name + '-csv').download = ids[i] + '.csv'
      $(name + '-csv').textContent =
        'CSV · ' + runs[i].history.length + ' states'
      $('line' + tag).textContent = tag + ' · ' + labels[i]
    }
    time.max = count - 1
    $('status').hidden = true
    $('display').hidden = false
    if (!views.length)
      for (const name of names) views.push(fieldView(name, palette))
    model = { runs, series, volume }
    geometry()
  } catch (err) {
    if (controller.signal.aborted) return
    model = null
    $('display').hidden = true
    $('status').hidden = false
    $('status').textContent =
      'The fields could not be displayed. Check WebGL or use the figures and the CSV downloads in the study.'
    console.error(err)
  }
}

$('depth').oninput = () => geometry()
$('mode').onchange = () => geometry()
$('azimuth').oninput = () => geometry(false)
$('quantity').onchange = () => frame(idx)
$('dataset').onchange = () => load(true)
for (const name of names) {
  $(name + '-pe').onchange = () => {
    const other = $(name === 'left' ? 'right-pe' : 'left-pe')
    if (other.value === $(name + '-pe').value)
      other.value = other.value === '30' ? '10' : '30'
    load()
  }
}
const initial = new URLSearchParams(location.search).get('run') || ''
const selected = Object.hasOwn(runs, initial) ? initial : 'taylor-2d-pe10'
const pe = selected.split('-pe')[1].split('-')[0]
$('left-pe').value = pe
$('right-pe').value = pe === '50' ? '10' : '50'
$('dataset').value = selected.endsWith('fine') ? 'check' : selected[7]
idx = selected.endsWith('fine') ? 3 : 4
load(true)
