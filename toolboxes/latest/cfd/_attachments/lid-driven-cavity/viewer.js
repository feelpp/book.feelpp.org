// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only
import {
  vtkActor,
  vtkMapper,
  vtkColorTransferFunction,
  vtkGenericRenderWindow,
  vtkDataArray,
  vtkPolyData,
  unzipSync,
  strFromU8,
} from '../../../cfpdes/_attachments/populations/vtk-modules.js'
import { isosurface, streamlines } from './geometry.js'

const $ = (id) => document.getElementById(id)
const format = (value) => String(+value.toPrecision(4))
const digits = (value) => value.toLocaleString('en-US')
const window3d = vtkGenericRenderWindow.newInstance({
  background: [0.949, 0.969, 0.982],
  listenWindowResize: false,
})
window3d.setContainer($('view'))
const renderer = window3d.getRenderer()
const camera = renderer.getActiveCamera()
const render = () => window3d.getRenderWindow().render()
function layer(rgb) {
  const mesh = vtkPolyData.newInstance()
  const actor = vtkActor.newInstance()
  const mapper = vtkMapper.newInstance()
  mapper.setInputData(mesh)
  actor.setMapper(mapper)
  const style = actor.getProperty()
  style.setLighting(false)
  style.setColor(...rgb)
  renderer.addActor(actor)
  function show([xyz, triangles]) {
    actor.setVisibility(triangles.length > 0)
    if (!triangles.length) return
    mesh.getPoints().setData(xyz, 3)
    mesh.getPolys().setData(triangles)
    mesh.modified()
  }
  return { actor, mapper, mesh, style, show }
}
const section = layer([1, 1, 1]),
  lines = layer([0.06, 0.12, 0.18]),
  surface = layer([0.94, 0.38, 0.09])
// The twelve cube edges locate the slice without obscuring it.
const box = layer([0.13, 0.28, 0.39])
const corners = Array.from({ length: 8 }, (_, i) => [i & 1, (i >> 1) & 1, (i >> 2) & 1])
box.mesh.getPoints().setData(new Float32Array(corners.flat()), 3)
const edges = []
for (let i = 0; i < 8; i++) for (const bit of [1, 2, 4]) if (!(i & bit)) edges.push(2, i, i + bit)
box.mesh.getLines().setData(new Uint32Array(edges))
box.style.setOpacity(0.55)
surface.style.setOpacity(0.38)
lines.style.setOpacity(0.82)
section.style.setEdgeColor(0.09, 0.17, 0.26)
const quantity = vtkDataArray.newInstance({ name: 'Field', values: new Float32Array(1) })
section.mesh.getPointData().addArray(quantity)
section.mapper.setUseLookupTableScalarRange(true)
section.mapper.setColorModeToMapScalars()
section.mapper.setScalarModeToUsePointFieldData()
section.mapper.setColorByArrayName('Field')

let run,
  files,
  catalog,
  timer,
  request = 0,
  angle = false,
  table
const floats = (key) =>
  new Float32Array(files[key].buffer, files[key].byteOffset, files[key].length / 4)
const indices = (key) =>
  new Uint32Array(files[key].buffer, files[key].byteOffset, files[key].length / 4)
function orient(oblique) {
  angle = oblique
  const z = run.dim === 3 ? 0.5 : 0
  camera.setParallelProjection(true)
  camera.setFocalPoint(0.5, 0.5, z)
  camera.setPosition(...(angle ? [2, 1.55, 2.4] : [0.5, 0.5, 3]))
  camera.setViewUp(0, 1, 0)
  camera.setParallelScale(
    (angle ? 0.82 : 0.533) * Math.max(1, $('view').clientHeight / $('view').clientWidth),
  )
  camera.setClippingRange(0.1, 10)
  render()
}

// Keep the same colour scale while stepping between saved times.
function scale() {
  const type = $('field').value
  let range = type === 'v' ? 0.65 : 1
  if (type === 'p') {
    range = 0
    for (let i = 0; i < run.states; i++)
      for (const p of floats('pressure' + i)) range = Math.max(range, Math.abs(p))
    range = Number(range.toPrecision(3)) || 1
  }
  const sequential = type === 'speed'
  const palette = sequential
    ? ['#182961', '#1c779d', '#11afa4', '#9ddc9a', '#f7dd69', '#ed8653', '#ac2752']
    : ['#193368', '#266ca0', '#77b6c8', '#f6f7ed', '#f6ba76', '#dd5d38', '#8e2348']
  const next = vtkColorTransferFunction.newInstance()
  const stops = sequential
    ? [0, 0.025, 0.085, 0.2, 0.4, 0.65, 1]
    : [-1, -0.6, -0.18, 0, 0.18, 0.6, 1]
  palette.forEach((hex, i) => {
    const rgb = hex
      .slice(1)
      .match(/../g)
      .map((s) => parseInt(s, 16) / 255)
    next.addRGBPoint(stops[i] * range, ...rgb)
  })
  section.mapper.setLookupTable(next)
  table?.delete()
  table = next
  $('scale').style.background =
    'linear-gradient(to right,' +
    palette
      .map((hex, i) => hex + ' ' + 100 * (sequential ? stops[i] : (1 + stops[i]) / 2) + '%')
      .join(',') +
    ')'
  const tick = sequential ? [0, 0.25, 0.5, 0.75, 1] : [-1, -0.5, 0, 0.5, 1]
  $('ticks').replaceChildren(
    ...tick.map((s) => {
      const span = document.createElement('span')
      span.textContent = format(s * range)
      return span
    }),
  )
}

let profiles, ghia, erturk
async function csv(name) {
  const response = await fetch(name + '.csv')
  if (!response.ok) throw Error('Profile data unavailable')
  const rows = (await response.text()).trim().split(/\r?\n/).slice(1)
  return rows.map((line) => line.split(','))
}

function graph(index) {
  const u = $('component').value === 'u'
  const points = (rows) =>
    run.steady ? rows.filter((r) => r[0] === run.selector && r[1] === $('component').value) : []
  const circles = points(ghia),
    triangles = points(erturk)
  $('component').hidden = !run.steady
  const pairs = run.steady
    ? profiles.filter((r) => r[0] === run.selector).map((r) => [+r[1], +r[u ? 2 : 3]])
    : run.trace.map((r) => [r[0], r[4]])
  const extents = [
    ...pairs.map((r) => r[1]),
    ...circles.map((r) => +r[3]),
    ...triangles.map((r) => +r[3]),
  ]
  const low = Math.min(0, ...extents),
    high = Math.max(0.001, ...extents)
  const x = (s) => 38 + (194 * s) / pairs.at(-1)[0],
    y = (v) => 109 - (93 * (v - low)) / (high - low)
  const path = pairs.map(([s, v]) => x(s) + ',' + y(v)).join(' ')
  const dot = run.steady
    ? ''
    : '<circle fill="#cd5623" r="4" cx="' +
      x(pairs[index][0]) +
      '" cy="' +
      y(pairs[index][1]) +
      '"/>'
  $('metric').textContent = run.steady ? 'Centreline profiles' : 'Near-lid u over time'
  const label = run.steady ? (u ? 'Height y' : 'Position x') : 'Time t'
  const legend = ['<span style="color:#047671">━ Feel++</span>']
  const differences = []
  const markers = []
  for (const [name, rows, color, symbol] of [
    ['Ghia', circles, '#b9461c', '●'],
    ['Erturk', triangles, '#7047af', '▲'],
  ]) {
    if (!rows.length) continue
    legend.push('<span style="color:' + color + '">' + symbol + ' ' + name + '</span>')
    differences.push(name + ' ' + format(Math.max(...rows.map((r) => Math.abs(+r[5])))))
    for (const row of rows) {
      const px = x(+row[2]),
        py = y(+row[3])
      const title =
        '<title>' +
        name +
        ' at ' +
        format(+row[2]) +
        ', reference ' +
        format(+row[3]) +
        ', Feel++ ' +
        format(+row[4]) +
        '</title>'
      markers.push(
        '<g transform="translate(' +
          px +
          ',' +
          py +
          ')" fill="' +
          color +
          '" stroke="white" stroke-width="1">' +
          (name === 'Ghia'
            ? '<circle r="4.4">' + title + '</circle>'
            : '<path d="M0 -5 L5 4 H-5 Z">' + title + '</path>') +
          '</g>',
      )
    }
  }
  $('legend').innerHTML = legend.join(' ')
  $('difference').textContent = differences.length ? 'Max |Δ| · ' + differences.join(' · ') : ''
  const axes = '<path d="M38 16 V109 H232 M38 ' + y(0) + ' H232" stroke="#b8cbd8" fill="none"/>'
  const labels =
    '<g fill="#455e76" font-size="12"><text x="0" y="20">' +
    Number(high.toPrecision(2)) +
    '</text><text x="0" y="111">' +
    Number(low.toPrecision(2)) +
    '</text><text x="37" y="130">0</text><text x="110" y="130">' +
    label +
    '</text><text text-anchor="end" x="232" y="130">' +
    format(pairs.at(-1)[0]) +
    '</text></g>'
  $('plot').innerHTML =
    axes +
    labels +
    '<polyline stroke="#047671" stroke-width="2" fill="none" points="' +
    path +
    '"/>' +
    dot +
    markers.join('')
  $('plot').setAttribute(
    'aria-label',
    $('metric').textContent + ', range ' + format(low) + ' to ' + format(high),
  )
  $('sample').textContent = format(run.trace[index][1])
}
function speed(v) {
  const values = new Float32Array(v.length / 3)
  for (let i = 0; i < values.length; i++)
    values[i] = Math.hypot(v[3 * i], v[3 * i + 1], v[3 * i + 2])
  return values
}
function paint() {
  if (!run) return
  const i = +$('time').value
  const velocity = floats('velocity' + i)
  const field = $('field').value
  const values =
    field === 'speed'
      ? speed(velocity)
      : field === 'p'
        ? floats('pressure' + i)
        : velocity.filter((_, k) => k % 3 === (field === 'u' ? 0 : 1))
  quantity.setData(values, 1)
  section.mesh.modified()
  section.style.setEdgeVisibility($('edges').checked)
  if (field === 'speed' && !run.steady) lines.style.setColor(0.96, 0.96, 0.89)
  else lines.style.setColor(0.06, 0.12, 0.18)
  if ($('vectors').checked)
    lines.show(
      streamlines(floats('lines' + i), indices('counts' + i), run.dim === 3 ? 0.502 : 0.002),
    )
  else lines.actor.setVisibility(false)
  const iso = run.dim === 3 && $('iso').checked
  $('levelRow').hidden = !iso
  $('threshold').textContent = format(+$('level').value)
  if (iso)
    surface.show(
      isosurface(
        floats('xyz3d'),
        indices('tets'),
        speed(floats('velocity3d' + i)),
        +$('level').value,
      ),
    )
  else surface.actor.setVisibility(false)
  graph(i)
  $('instant').textContent = 't = ' + run.times[i].toFixed(3)
  $('time').setAttribute('aria-valuetext', $('instant').textContent)
  render()
}

function pause() {
  clearInterval(timer)
  $('play').textContent = 'Play'
  timer = null
}
function address(file) {
  return 'https://girder.math.unistra.fr/api/v1/file/' + file.file_id + '/download'
}
async function load(id) {
  const turn = ++request
  const previous = run && !run.steady ? run.times[+$('time').value] : undefined
  pause()
  run = null
  $('status').textContent = 'Reading recorded fields…'
  $('status').hidden = false
  $('results').hidden = true
  $('run').value = id
  const entry = catalog[id]
  for (const key of ['archive', 'scene', 'recipe']) $(key).href = address(entry[key])
  const link = new URL(location.href)
  link.hash = id
  $('open').href = link.href
  history.replaceState(null, '', link.href)
  try {
    const response = await fetch(address(entry.scene))
    if (!response.ok) throw new Error('Download failed')
    const data = await response.arrayBuffer()
    const digest = await crypto.subtle.digest('SHA-256', data)
    const hex = Array.from(new Uint8Array(digest), (b) => b.toString(16).padStart(2, '0')).join('')
    if (hex !== entry.scene.sha256 || data.byteLength !== entry.scene.size)
      throw new Error('Invalid archive')
    if (turn !== request) return
    files = unzipSync(new Uint8Array(data))
    const info = JSON.parse(strFromU8(files['run.json']))
    if (
      info.selector !== id ||
      info.dim !== entry.dim ||
      info.cells !== entry.cells ||
      info.Re !== entry.Re ||
      info.states !== entry.states ||
      info.times.length !== info.states
    )
      throw new Error('Different run')
    run = info
    const cube = run.dim === 3
    $('mesh').textContent = digits(run.cells) + (cube ? ' tetrahedra' : ' triangles')
    box.actor.setVisibility(cube)
    $('angle').hidden = !cube
    $('isoRow').hidden = !cube
    $('re').disabled = !run.steady
    $('cut').textContent = cube
      ? 'Section at z = 0.5. Orange marks the speed surface in the full cube.'
      : 'Unit square. The lid moves to the right.'
    $('note').textContent =
      (run.steady
        ? 'Steady solution. The profile uses 100 solver samples. Markers show published values at the same Reynolds number. The errors use linear interpolation to the reference stations.'
        : 'Startup from rest. The chart samples u at x = 0.5, y = 0.97' +
          (cube ? ', z = 0.5.' : '.')) +
      (cube
        ? ' Lines follow the in-plane projection of velocity.'
        : ' Lines follow the instantaneous velocity.') +
      ' All quantities are dimensionless.'
    $('clock').hidden = run.steady
    $('time').max = run.states - 1
    const match = run.times.indexOf(previous)
    $('time').value = match < 0 ? run.states - 1 : match
    section.show([floats('xyz'), indices('polys')])
    scale()
    $('status').hidden = true
    $('results').hidden = false
    window3d.resize()
    paint()
    orient(cube)
  } catch {
    if (turn !== request) return
    run = null
    $('results').hidden = true
    $('status').hidden = false
    $('status').textContent =
      'The recorded fields could not be verified or displayed. Download the measurements below or choose another run.'
  }
}
function select(id) {
  const entry = catalog[id]
  const mode = entry.states === 1 ? 'steady' : entry.dim + 'd'
  const entries = Object.entries(catalog).filter(([, e]) =>
    mode === 'steady' ? e.states === 1 : e.states > 1 && mode === e.dim + 'd',
  )
  for (const button of $('modes').children)
    button.setAttribute('aria-pressed', String(button.value === mode))
  const numbers = [...new Set(entries.map(([, e]) => e.Re))].sort((a, b) => a - b)
  $('re').replaceChildren(...numbers.map((re) => new Option(digits(re), re)))
  $('re').value = entry.Re
  const meshes = entries
    .filter(([, e]) => e.Re === entry.Re)
    .sort((a, b) => a[1].cells - b[1].cells)
  $('run').replaceChildren(
    ...meshes.map(
      ([key, e]) => new Option(digits(e.cells) + (e.dim === 3 ? ' tets' : ' triangles'), key),
    ),
  )
  load(id)
}
$('field').onchange = () => {
  if (run) {
    scale()
    paint()
  }
}
for (const id of ['vectors', 'edges', 'iso', 'level']) $(id).oninput = paint
$('angle').onclick = () => orient(true)
$('reset').onclick = () => orient(false)
$('time').oninput = () => {
  pause()
  paint()
}
$('run').onchange = () => load($('run').value)
$('re').onchange = () =>
  select(
    Object.keys(catalog).find(
      (id) => catalog[id].states === 1 && catalog[id].Re === +$('re').value,
    ),
  )
$('play').onclick = () => {
  if (timer) return pause()
  $('play').textContent = 'Pause'
  const tick = () => {
    $('time').value = (+$('time').value + 1) % run.states
    paint()
    if (+$('time').value === run.states - 1) pause()
  }
  timer = setInterval(tick, 160)
  tick()
}
new ResizeObserver(() => {
  if (run && !$('results').hidden) {
    window3d.resize()
    orient(angle)
  }
}).observe($('view'))
document.addEventListener('visibilitychange', () => {
  if (document.hidden) pause()
})
async function start() {
  const manifest = await fetch('datasets.json')
  if (!manifest.ok) throw new Error('Unavailable')
  catalog = await manifest.json()
  $('component').onchange = () => {
    if (run) graph(+$('time').value)
  }
  ;[profiles, ghia, erturk] = await Promise.all(['profiles', 'validation', 'erturk'].map(csv))
  for (const [mode, title, id] of [
    ['steady', 'Steady · 2D', 'cavity-10000'],
    ['2d', 'Startup · 2D', 'cavity-start-2d'],
    ['3d', 'Startup · 3D', 'cavity-start-3d'],
  ]) {
    const button = document.createElement('button')
    button.value = mode
    button.textContent = title
    button.onclick = () => select(id)
    $('modes').append(button)
  }
  const id = location.hash.slice(1)
  select(Object.hasOwn(catalog, id) ? id : 'cavity-10000')
}
start().catch(() => {
  $('status').textContent = 'The list of recorded fields is unavailable.'
})
