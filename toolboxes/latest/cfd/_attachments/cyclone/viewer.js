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
import { isosurface, tubes } from './geometry.js'

const $ = (id) => document.getElementById(id)
const nominal = 'Steady · adapted',
  start = 'Startup · adapted'
const runs = {
  1: [
    ['1', nominal],
    ['1-base', 'Steady · initial'],
    ['stokes', 'Stokes · initial'],
  ],
  10: [
    ['10', nominal],
    ['10-base', 'Steady · initial'],
  ],
  100: [
    ['100-long', 'Startup · 25 ms · initial'],
    ['100-start', 'Startup · 10 ms · initial'],
    ['100-wide', 'Startup · 50 ms · initial'],
    ['100', nominal],
    ['100-base', 'Steady · initial'],
  ],
  3000: [
    ['3000', start],
    ['3000-base', 'Startup · initial'],
  ],
  4000: [
    ['4000', start],
    ['4000-base', 'Startup · initial'],
  ],
}
const format = (n) =>
  Number(n.toPrecision(4)).toLocaleString('en-US', { maximumSignificantDigits: 4 })
const colors = ['#223572', '#216caa', '#26aba8', '#c5df96', '#fbd369', '#ec7056', '#a8274c']
$('palette').style.background = 'linear-gradient(to right,' + colors.join(',') + ')'
const win = vtkGenericRenderWindow.newInstance({
  background: [0.953, 0.972, 0.985],
  listenWindowResize: false,
})
win.setContainer($('view'))
const renderer = win.getRenderer(),
  camera = renderer.getActiveCamera()
const render = () => win.getRenderWindow().render()
const actors = []
let datasets
const download = (entry) =>
  'https://girder.math.unistra.fr/api/v1/file/' + entry.file_id + '/download'
let fields,
  info,
  index = 0,
  timer,
  request = 0,
  slices = [],
  lines,
  surface,
  shell
const floats = (name) =>
  new Float32Array(fields[name].buffer, fields[name].byteOffset, fields[name].byteLength / 4)
const ints = (name) =>
  new Uint32Array(fields[name].buffer, fields[name].byteOffset, fields[name].byteLength / 4)
function layer(color) {
  const poly = vtkPolyData.newInstance(),
    mapper = vtkMapper.newInstance(),
    actor = vtkActor.newInstance()
  mapper.setInputData(poly)
  actor.setMapper(mapper)
  const property = actor.getProperty()
  property.setColor(...color)
  property.setLighting(false)
  property.setEdgeColor(0.08, 0.15, 0.23)
  renderer.addActor(actor)
  const set = ([xyz, faces]) => {
    poly.getPoints().setData(xyz, 3)
    poly.getPolys().setData(faces)
    poly.modified()
    actor.setVisibility(faces.length > 0)
  }
  const result = { poly, mapper, actor, property, set }
  actors.push(result)
  return result
}
function pressure(z) {
  const part = layer([1, 1, 1]),
    xyz = floats('xyz' + z)
  part.set([xyz, ints('polys' + z)])
  part.values = floats('pressure' + z)
  part.data = vtkDataArray.newInstance({
    name: 'Pressure',
    values: new Float32Array(xyz.length / 3),
  })
  part.poly.getPointData().addArray(part.data)
  part.mapper.setUseLookupTableScalarRange(true)
  part.mapper.setColorModeToMapScalars()
  part.mapper.setScalarModeToUsePointFieldData()
  part.mapper.setColorByArrayName('Pressure')
  part.z = String(z || 'shell')
  return part
}
function cameraView(mode) {
  const full = mode === 'full',
    top = mode === 'top'
  const center = top ? Number($('plane').value) || 128 : full ? 112 : 131
  const offset = top ? [0, 0, 90] : mode === 'side' ? [0, -90, 0] : [68, -44, 50]
  camera.setParallelProjection(true)
  const y = top ? -3 : full ? 0 : -2
  camera.setFocalPoint(0, y, center)
  camera.setPosition(offset[0], offset[1] + y, offset[2] + center)
  camera.setViewUp(0, top ? 1 : 0, top ? 0 : 1)
  camera.setParallelScale(
    Math.max(full ? 44 : top ? 14 : 16.5, (11 * $('view').clientHeight) / $('view').clientWidth),
  )
  camera.setClippingRange(1, 240)
  render()
}
function adjustPressure() {
  const mode = $('plane').value
  const visible = slices.filter((p) => (mode === 'all' ? p.z !== 'shell' : mode === p.z))
  $('quantity').parentElement.hidden = !visible.length
  if (!visible.length) return
  // Lock the pressure scale over all saved frames for the selected planes.
  let lo = Infinity,
    hi = -Infinity
  const adapt = $('rescale').checked
  for (const p of visible)
    for (const v of adapt ? p.data.getData() : p.values) {
      lo = Math.min(lo, v)
      hi = Math.max(hi, v)
    }
  $('quantity').textContent = adapt ? 'Pressure (Pa) · this frame' : 'Pressure (Pa) · fixed'
  if (hi === lo) {
    lo -= 0.5
    hi += 0.5
  }
  const lut = vtkColorTransferFunction.newInstance()
  colors.forEach((s, i) =>
    lut.addRGBPoint(
      lo + ((hi - lo) * i) / (colors.length - 1),
      ...s
        .slice(1)
        .match(/../g)
        .map((a) => parseInt(a, 16) / 255),
    ),
  )
  for (const p of visible) p.mapper.setLookupTable(lut)
  $('min').textContent = format(lo)
  $('max').textContent = format(hi)
}
function updateStyle() {
  if (!info) return
  const mode = $('plane').value
  for (const p of slices) {
    p.actor.setVisibility(mode === 'all' ? p.z !== 'shell' : mode === p.z)
    p.property.setOpacity(Number($('alpha').value) / 100)
    p.property.setEdgeVisibility($('edges').checked)
  }
  shell.actor.setVisibility($('skin').checked && mode !== 'shell')
  surface.property.setOpacity(Number($('opacity').value) / 100)
  surface.actor.setVisibility($('iso').checked && surface.poly.getNumberOfPoints() > 0)
  lines.actor.setVisibility($('stream').checked && lines.poly.getNumberOfPoints() > 0)
  $('alphaVal').textContent = $('alpha').value + '%'
  $('opacityVal').textContent = $('opacity').value + '%'
  $('thresholdVal').textContent = Number($('threshold').value).toFixed(2)
  $('notice').textContent =
    index === 0 && info.states > 1
      ? 'At rest. Advance time to see the flow.'
      : $('iso').checked && !surface.poly.getNumberOfPoints()
        ? 'No crossing at this speed. Lower the threshold.'
        : 'Drag to rotate. Scroll to zoom.'
  render()
}
function updateIso() {
  const xyz = floats('nodes'),
    count = xyz.length / 3
  const speed = floats('speed').subarray(index * count, (index + 1) * count)
  surface.set(isosurface(xyz, ints('tets'), speed, Number($('threshold').value)))
  updateStyle()
}
function chart() {
  const trace = info.trace
  const hi = Math.max(...trace.map((r) => r[1])),
    lo = Math.min(...trace.map((r) => r[1]))
  const x = (i) => 90 + (540 * trace[i][0]) / trace.at(-1)[0]
  const y = (v) => 55 - (44 * (v - lo)) / (hi - lo)
  const svg = $('chart')
  svg.replaceChildren()
  function draw(name, attrs, text = '') {
    const item = document.createElementNS(svg.namespaceURI, name)
    for (const [key, value] of Object.entries(attrs)) item.setAttribute(key, value)
    item.textContent = text
    svg.append(item)
  }
  draw('text', { x: 0, y: 16, fill: '#244964' }, format(hi) + ' Pa')
  draw('text', { x: 0, y: 57, fill: '#244964' }, format(lo) + ' Pa')
  draw('path', { d: 'M90 10V55H630', stroke: '#9baebb', fill: 'none' })
  draw('polyline', {
    points: trace.map((r, i) => x(i) + ',' + y(r[1])).join(' '),
    fill: 'none',
    stroke: '#086c64',
    'stroke-width': 2,
  })
  draw('circle', { cx: x(index), cy: y(trace[index][1]), r: 5, fill: '#dc5a21' })
}
function paint() {
  index = Number($('time').value)
  for (const p of slices) {
    const data = p.data.getData(),
      start = data.length * index
    data.set(p.values.subarray(start, start + data.length))
    p.data.modified()
    p.poly.modified()
  }
  if ($('rescale').checked) adjustPressure()
  lines.set(tubes(floats('lines' + index), ints('counts' + index)))
  const [time, dp, swirl] = info.trace[index]
  $('instant').textContent = format(time * 1000) + ' ms'
  $('time').setAttribute('aria-valuetext', $('instant').textContent)
  $('delta').textContent = format(dp) + ' Pa'
  $('swirl').textContent = format(swirl * 1000) + ' mm/s'
  if (info.states > 1) chart()
  updateIso()
}
function pause() {
  clearInterval(timer)
  timer = undefined
  $('play').textContent = 'Play'
}
async function load(id) {
  const turn = ++request
  const previous = info?.states > 1 ? { re: info.Re, t: info.trace[index][0] } : null
  pause()
  $('status').hidden = false
  $('status').textContent = 'Reading recorded fields…'
  $('clock').hidden = true
  $('view').style.visibility = 'hidden'
  // A slow or failed request must not pair the new selection with the previous run's data.
  $('quantity').parentElement.hidden = true
  for (const key of ['state', 'mesh', 'speed', 'delta', 'swirl', 'notice', 'caption'])
    $(key).textContent = ''
  for (const key of ['download', 'source', 'recipe']) $(key).removeAttribute('href')
  info = null
  try {
    datasets ??= await (await fetch('datasets.json')).json()
    if (turn !== request) return
    const archive = datasets[id].scene
    const response = await fetch(download(archive), { credentials: 'omit' })
    if (!response.ok) throw Error('Missing fields')
    const bytes = await response.arrayBuffer()
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
    if (
      bytes.byteLength !== archive.size ||
      Array.from(digest, (v) => v.toString(16).padStart(2, '0')).join('') !== archive.sha256
    )
      throw Error('The recorded fields failed verification')
    if (turn !== request) return
    fields = unzipSync(new Uint8Array(bytes))
    info = JSON.parse(strFromU8(fields['run.json']))
    for (const p of actors.splice(0)) {
      renderer.removeActor(p.actor)
      p.actor.delete()
      p.mapper.delete()
      p.poly.delete()
    }
    shell = layer([0.15, 0.42, 0.55])
    shell.set([floats('xyz'), ints('polys')])
    shell.property.setOpacity(0.075)
    slices = [...info.planes, ''].map(pressure)
    surface = layer([0.95, 0.38, 0.07])
    lines = layer([0.035, 0.13, 0.24])
    $('mesh').textContent = info.tetrahedra.toLocaleString('en-US') + ' tetrahedra'
    $('speed').textContent = format(info.speed * 1000) + ' mm/s'
    $('state').textContent =
      info.states === 1 ? 'Stationary' : 'Startup · ' + info.states + ' states'
    $('time').max = info.states - 1
    const match = previous?.re === info.Re ? info.trace.findIndex((r) => r[0] === previous.t) : -1
    $('time').value = match < 0 ? info.states - 1 : match
    $('clock').hidden = info.states === 1
    $('download').href = download(archive)
    $('source').href = download(datasets[id].archive)
    $('recipe').href = download(datasets[id].recipe)
    const hash = id === '100' ? '100-steady' : runs[info.Re][0][0] === id ? info.Re : id
    history.replaceState(null, '', '#' + hash)
    $('caption').textContent =
      info.states === 1
        ? 'Steady solution. The arrows follow the local velocity.'
        : 'Move through the recorded fields. The dot tracks Δp. Each line follows the instantaneous velocity.'
    $('view').style.visibility = 'visible'
    win.resize()
    adjustPressure()
    cameraView('reset')
    paint()
    $('status').hidden = true
  } catch (e) {
    if (turn !== request) return
    info = null
    $('status').textContent =
      'The 3D view is unavailable. Use the figures and the measurements CSV.'
    $('view').style.visibility = 'hidden'
    console.error(e)
  }
}
function select(re, id) {
  for (const b of $('steps').children) b.setAttribute('aria-pressed', String(b.value === re))
  $('run').replaceChildren(...runs[re].map(([key, title]) => new Option(title, key)))
  if (id) $('run').value = id
  load($('run').value)
}
for (const re of Object.keys(runs)) {
  const b = document.createElement('button')
  b.value = re
  const preview = new Image()
  preview.src = 're' + re + '.png'
  preview.alt = ''
  b.append(preview, Number(re).toLocaleString('en-US'))
  b.onclick = () => select(re)
  $('steps').append(b)
}
$('run').onchange = () => load($('run').value)
for (const name of ['reset', 'top', 'side', 'full']) $(name).onclick = () => cameraView(name)
$('plane').onchange = $('rescale').onchange = () => {
  if (info) {
    adjustPressure()
    updateStyle()
  }
}
for (const name of ['opacity', 'alpha', 'iso', 'skin', 'stream', 'edges'])
  $(name).oninput = updateStyle
$('threshold').oninput = () => {
  if (info) updateIso()
}
$('time').oninput = () => {
  pause()
  paint()
}
$('play').onclick = () => {
  if (timer) {
    pause()
    return
  }
  if (index === info.states - 1) {
    $('time').value = 0
    paint()
  }
  $('play').textContent = 'Pause'
  timer = setInterval(() => {
    $('time').value = index + 1
    paint()
    if (index >= info.states - 1) pause()
  }, 180)
}
new ResizeObserver(() => win.resize()).observe($('view'))
function openLink() {
  const id = location.hash.slice(1)
  if (id === '100-steady') {
    select('100', '100')
    return
  }
  if (Object.hasOwn(runs, id)) {
    select(id)
    return
  }
  const re = Object.keys(runs).find((key) => runs[key].some((row) => row[0] === id))
  if (re) select(re, id)
  else select('1')
}
window.addEventListener('hashchange', openLink)
openLink()
