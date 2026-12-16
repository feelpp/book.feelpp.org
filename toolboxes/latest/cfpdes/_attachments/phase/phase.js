// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only
import { unzipSync, strFromU8 } from '../populations/vtk-modules.js'
import { fieldView, energyPlot } from './plot.js'

import { layers } from './layers.js'

const runs = [
  {
    id: 'spinodal-2d',
    label: '2D · Phase separation',
    frames: 100,
    initial: 48,
    bytes: 7500197,
    file: '6b21f1de2db54981c18bbbc1',
    digest: 'faa613fb4323119fb9e64798548610420c0c5be461ee615576391efa7eb79f36',
  },
  {
    id: 'spinodal-3d',
    label: '3D · Phase separation',
    frames: 61,
    initial: 60,
    bytes: 2278297,
    file: '6b21f1de2db54981c18bbbd0',
    digest: '1335647cdd71eecbdadd9e37e2eb4cd11f9aaf603f045682fa5c9a50581a756c',
  },
  {
    id: 'phase-2d',
    label: '2D · Shipped sine wave',
    frames: 100,
    initial: 12,
    bytes: 115914,
    file: '6b21f1dd2db54981c18bbbbb',
    digest: '1763bd4725831396767314f581147182de5b8bd99882c66b05971b7e9ceb9797',
  },
]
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
function check(value) {
  if (!value) throw new Error('Invalid Cahn–Hilliard series')
}
const pretty = (value) => String(Number(value.toPrecision(7)))
function range(bounds, j) {
  if (j === 0 && bounds[1] > bounds[0]) return bounds
  const extent = Math.max(Math.abs(bounds[0]), Math.abs(bounds[1])) || 1
  return [-extent, extent]
}
function frame(index) {
  if (!model) return
  const { history, fields, nodes, limits } = model
  const last = history.length - 1
  idx = Math.max(0, Math.min(last, index))
  const row = history[idx]
  time.value = idx
  const stamp = 't = ' + pretty(row[0])
  $('timestamp').textContent = stamp
  time.setAttribute('aria-valuetext', stamp)
  $('counter').textContent = 'Frame ' + (idx + 1) + ' / ' + history.length
  $('first').disabled = $('prev').disabled = idx === 0
  $('last').disabled = $('next').disabled = idx === last
  $('mass').textContent = pretty(row[1])
  $('drift').textContent = (row[1] - history[0][1]).toExponential(3)
  $('energy').textContent = pretty(row[4])
  for (const [j, view] of views.entries()) {
    const k = nodes * (2 * idx + j)
    const bounds = row.slice(5 + 2 * j, 7 + 2 * j)
    const current = $('contrast').checked ? range(bounds, j) : limits[j]
    view.paint(
      fields.subarray(k, k + nodes),
      bounds,
      current,
      $('mesh').getAttribute('aria-pressed') === 'true'
    )
  }
  energyPlot($('chart'), history, idx)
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

async function read(run, signal) {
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
    (dimension === 2 || dimension === 3) &&
      history.length === run.frames &&
      history[0][0] === 0
  )
  check(
    history.every(
      (row, i) =>
        row.length === 9 &&
        row.every(Number.isFinite) &&
        (!i || row[0] > history[i - 1][0])
    )
  )
  const xyz = new Float32Array(files['xyz.f32'].buffer)
  const indices = new Uint32Array(files['cells.u32'].buffer)
  const fields = new Float32Array(files['fields.f32'].buffer)
  check(
    fields.length === 2 * nodes * run.frames &&
      xyz.length === 3 * nodes &&
      indices.length === (dimension + 1) * cells
  )
  check(
    indices.every((i) => i < nodes) &&
      xyz.every(Number.isFinite) &&
      fields.every(Number.isFinite)
  )
  const limits = [0, 1].map((j) =>
    range(
      [
        Math.min(...history.map((row) => row[5 + 2 * j])),
        Math.max(...history.map((row) => row[6 + 2 * j])),
      ],
      j
    )
  )
  return { history, nodes, cells, dimension, xyz, indices, fields, limits }
}

function camera() {
  const hasCube = Boolean(model.layers)
  const cube = hasCube && $('mode').value === 'cube'
  const height = hasCube ? model.layers.heights[$('depth').valueAsNumber] : 0
  $('level').textContent = 'z = ' + height
  $('rotation').hidden = !cube
  for (const view of views)
    view.camera(cube, height, $('azimuth').valueAsNumber)
  return [height, cube]
}
function geometry() {
  if (!model) return
  const [height, cube] = camera()
  const faces = model.layers
    ? model.layers.section(height, cube)
    : model.indices
  for (const view of views) view.init(model.xyz, faces)
  frame(idx)
}
$('depth').oninput = geometry
$('mode').onchange = geometry
$('azimuth').oninput = () => {
  if (!model) return
  camera()
  frame(idx)
}

async function load(id) {
  pause()
  request?.abort()
  const controller = (request = new AbortController())
  model = null
  $('status').hidden = false
  $('status').textContent = 'Reading the saved fields…'
  $('display').hidden = true
  try {
    const run = runs.find((r) => r.id === id)
    const data = await read(run, controller.signal)
    if (controller.signal.aborted) return
    $('display').hidden = false
    $('status').hidden = true
    $('space').textContent =
      data.nodes.toLocaleString('en-US') +
      ' nodes · ' +
      data.cells.toLocaleString('en-US') +
      (data.dimension === 3 ? ' tetrahedra' : ' triangles')
    $('details').textContent =
      'Model time · Δt = ' + pretty(data.history[1][0]) + ' · VTK.js'
    $('csv').href = run.id + '/history.csv'
    $('csv').download = run.id + '.csv'
    time.max = data.history.length - 1
    if (!views.length) views.push(fieldView('c'), fieldView('mu'))
    $('volume').hidden = data.dimension !== 3
    if (data.dimension === 3) {
      data.layers = layers(data.xyz, data.indices)
      $('depth').max = data.layers.heights.length - 1
      $('depth').value = $('depth').max
      $('mode').value = 'cube'
    }
    $('contrast').checked = false
    $('mesh').setAttribute('aria-pressed', 'false')
    model = data
    idx = run.initial
    geometry()
  } catch (error) {
    if (controller.signal.aborted) return
    model = null
    $('display').hidden = true
    $('status').hidden = false
    $('status').textContent =
      'The fields could not be displayed. Check WebGL or use the figures and the measurements in the study.'
    console.error(error)
  }
}
$('dataset').replaceChildren(...runs.map((r) => new Option(r.label, r.id)))
$('choice').hidden = runs.length < 2
$('dataset').onchange = () => load($('dataset').value)
const start = new URLSearchParams(location.search).get('run')
if (runs.some((r) => r.id === start)) $('dataset').value = start
load($('dataset').value)
