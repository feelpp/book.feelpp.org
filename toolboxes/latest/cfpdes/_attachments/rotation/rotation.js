// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only
import { unzipSync, strFromU8 } from '../populations/vtk-modules.js'
import { fieldView } from '../phase/plot.js'
import { drawChart } from '../transport/chart.js'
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
const diverging = [
  '#184295',
  '#4c8acf',
  '#bdd8ef',
  '#f9f8f2',
  '#f4be90',
  '#d85c37',
  '#8b1622',
]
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
const views = {}
let idx = 39,
  model,
  playing = 0,
  request
function check(ok) {
  if (!ok) throw new Error('Invalid rotating hill data')
}

// Verify each complete archive before decoding its cell-local degrees of freedom.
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
  const { history, nodes, cells, corner_error: radius } = meta
  check(
    meta.dimension === 2 &&
      history.length === 158 &&
      radius > 0 &&
      Number.isFinite(radius)
  )
  check(
    history.every(
      (row, i) =>
        row.length === 12 &&
        row.every(Number.isFinite) &&
        Math.abs(row[0] - i * 0.04) < 1e-8
    )
  )
  const points = new Float32Array(files['xy.f32'].buffer)
  const indices = new Uint32Array(files['cells.u32'].buffer)
  const fields = new Float32Array(files['fields.f32'].buffer)
  check(
    points.length === 2 * nodes &&
      points.every((x) => Number.isFinite(x) && Math.abs(x) <= 1)
  )
  check(indices.length === cells * 3 && indices.every((x) => x < nodes))
  check(
    fields.length === history.length * indices.length &&
      fields.every(Number.isFinite)
  )
  // Give each triangle three independent points. Sharing a vertex would average DG traces.
  const xyz = new Float32Array(indices.length * 3)
  const triangles = new Uint32Array(indices.length)
  indices.forEach((v, i) => {
    triangles[i] = i
    xyz[3 * i] = 0.5 * (1 + points[2 * v])
    xyz[3 * i + 1] = 0.5 * (1 + points[2 * v + 1])
  })
  const reference = history.map((row) => [
    row[0],
    null,
    0,
    1,
    row[9],
    row[10],
    0,
    0,
  ])
  const limits = [
    Math.min(0, ...history.map((r) => r[8])),
    Math.max(1, ...history.map((r) => r[3])),
  ]
  return {
    history,
    reference,
    radius,
    points,
    indices,
    fields,
    xyz,
    triangles,
    limits,
    cells,
  }
}

function paint(name, data, bounds, limits) {
  const view = (views[name] ||= fieldView(
    name,
    name === 'error' ? diverging : palette
  ))
  if (view.mesh !== model.xyz) {
    view.init(model.xyz, model.triangles)
    view.camera(false, 0, 0)
    view.mesh = model.xyz
  }
  view.paint(
    data,
    bounds,
    limits,
    $('mesh').getAttribute('aria-pressed') === 'true'
  )
}

function mark(name, x, y) {
  const pin = $(name + '-pin')
  pin.style.left = 50 * (1 + x) + '%'
  pin.style.top = 50 * (1 - y) + '%'
  $(name + '-score').textContent =
    '(' + x.toFixed(4) + ', ' + y.toFixed(4) + ')'
}

function frame(index) {
  if (!model) return
  const { history, reference, radius, points, indices, fields, limits } = model
  const last = history.length - 1
  idx = Math.max(0, Math.min(last, index))
  const row = history[idx]
  time.value = idx
  const stamp = 't = ' + pretty(row[0])
  $('timestamp').textContent = stamp
  time.setAttribute('aria-valuetext', stamp)
  $('counter').textContent = 'Frame ' + (idx + 1) + ' / ' + (last + 1)
  $('first').disabled = $('prev').disabled = idx === 0
  $('last').disabled = $('next').disabled = idx === last
  const side = $('comparison').value
  $('exact-view').hidden = side !== 'exact'
  $('error-view').hidden = side !== 'error'
  const dg = fields.subarray(idx * indices.length, (idx + 1) * indices.length)
  const target = new Float32Array(dg.length)
  let low = Infinity,
    high = -Infinity
  for (let i = 0; i < dg.length; i++) {
    const v = 2 * indices[i]
    const exact = Math.exp(
      -10 * ((points[v] - row[9]) ** 2 + (points[v + 1] - row[10]) ** 2)
    )
    target[i] = side === 'error' ? dg[i] - exact : exact
    low = Math.min(low, target[i])
    high = Math.max(high, target[i])
  }
  paint('dg', dg, [row[8], row[3]], limits)
  paint(
    side,
    target,
    [low, high],
    side === 'error' ? [-radius, radius] : limits
  )
  mark('dg', row[4], row[5])
  mark('exact', row[9], row[10])
  $('error-score').textContent = 'L² error ' + pretty(row[7])
  drawChart(
    $('chart'),
    [history, reference],
    idx,
    Number($('quantity').value),
    seek
  )
}

function pause() {
  clearInterval(playing)
  playing = 0
  $('play').textContent = 'Play'
}
function play() {
  pause()
  if (idx === model.history.length - 1) frame(0)
  $('play').textContent = 'Pause'
  playing = setInterval(() => {
    frame(idx + 1)
    if (idx === model.history.length - 1) pause()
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
$('last').onclick = () => seek(model.history.length - 1)
$('next').onclick = () => seek(idx + 1)
$('prev').onclick = () => seek(idx - 1)
time.oninput = () => seek(time.valueAsNumber)

for (const id of ['markers', 'mesh'])
  $(id).onclick = () => {
    const active = $(id).getAttribute('aria-pressed') !== 'true'
    $(id).setAttribute('aria-pressed', String(active))
    if (id === 'markers') $('display').classList.toggle('plain', !active)
    frame(idx)
  }
$('quantity').onchange = () => frame(idx)
$('comparison').onchange = () => {
  frame(idx)
  views[$('comparison').value]?.resize()
}
document.addEventListener('visibilitychange', () => {
  if (document.hidden) pause()
})
new ResizeObserver(() => {
  if (!model) return
  views.dg?.resize()
  views[$('comparison').value]?.resize()
  frame(idx)
}).observe($('chart'))

async function load() {
  pause()
  request?.abort()
  const controller = (request = new AbortController())
  model = null
  $('display').hidden = true
  $('status').hidden = false
  const id = $('dataset').value
  $('status').textContent =
    'Reading ' + (runs[id].bytes / 1e6).toFixed(1) + ' MB of recorded fields…'
  try {
    const data = await read(id, controller.signal)
    if (controller.signal.aborted) return
    time.max = data.history.length - 1
    $('space').textContent = data.cells.toLocaleString('en-US') + ' triangles'
    $('csv').href = id + '.csv'
    $('csv').download = id + '.csv'
    $('status').hidden = true
    $('display').hidden = false
    model = data
    frame(idx)
  } catch (err) {
    if (controller.signal.aborted) return
    model = null
    $('display').hidden = true
    $('status').hidden = false
    $('status').textContent =
      'Could not display the fields. Check WebGL or use the figures and CSV links in the study.'
    console.error(err)
  }
}
$('dataset').onchange = load
const initial = new URLSearchParams(location.search).get('run') || ''
$('dataset').value = Object.hasOwn(runs, initial)
  ? initial
  : 'rotating-hill-coarse'
load()
