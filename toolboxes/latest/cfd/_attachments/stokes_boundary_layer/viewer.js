// SPDX-License-Identifier: MIT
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

import { finiteLayer, periodic } from './reference.js'

const byId = (id) => document.getElementById(id)
const shown = (id) => byId(id).getAttribute('aria-pressed') === 'true'
const heights = Array.from({ length: 51 }, (_, j) => j / 10)
const startup = finiteLayer(heights)

function curves(draw, measured, finite, harmonic) {
  // Put the periodic dots in the gaps of the dashed curve where all three coincide.
  if (shown('simulation')) draw(measured, '#006e83', 3.4)
  if (shown('finite')) draw(finite, '#c44913', 1.8, [6, 4])
  if (shown('periodic')) draw(harmonic, '#6848a1', 2.4, [0, 7, 2, 1])
}
const palette = ['183d84', '1385b1', 'f3f5f3', 'ed8444', 'ab253e']
const number = (v, places = 4) =>
  (Math.abs(v) < 0.5 * 10 ** -places ? 0 : v).toFixed(places).replace('-', '−')

function surface(meta, parts) {
  const box = byId('field')
  const win = vtkGenericRenderWindow.newInstance({ listenWindowResize: false, background: [1, 1, 1] })
  win.setContainer(box)
  win.getInteractor().unbindEvents()
  const ren = win.getRenderer()
  const actor = vtkActor.newInstance()
  const mapper = vtkMapper.newInstance()
  const colors = vtkColorTransferFunction.newInstance()
  palette.forEach((v, i) =>
    colors.addRGBPoint(i / 2 - 1, ...v.match(/../g).map((s) => parseInt(s, 16) / 255)),
  )
  mapper.setLookupTable(colors)
  mapper.setUseLookupTableScalarRange(true)
  mapper.setColorModeToMapScalars()
  mapper.setScalarModeToUsePointFieldData()
  mapper.setColorByArrayName('U')
  actor.setMapper(mapper)
  actor.getProperty().setLighting(false)
  actor.getProperty().setEdgeColor(0.13, 0.27, 0.35)
  ren.addActor(actor)
  const camera = ren.getActiveCamera()
  camera.setParallelProjection(true)
  camera.setFocalPoint(4, 2.5, 0)
  camera.setPosition(4, 2.5, 12)
  camera.setViewUp(0, 1, 0)
  camera.setParallelScale(2.5)
  camera.setClippingRange(1, 40)
  const mesh = vtkPolyData.newInstance()
  mesh.getPoints().setData(new Float32Array(parts.points.buffer), 3)
  mesh.getPolys().setData(new Uint32Array(parts.cells.buffer))
  const u = vtkDataArray.newInstance({ name: 'U', values: new Float32Array(meta.nodes) })
  mesh.getPointData().addArray(u)
  mapper.setInputData(mesh)
  const render = () => win.getRenderWindow().render()
  byId('mesh').onchange = (e) => {
    actor.getProperty().setEdgeVisibility(e.target.checked)
    render()
  }
  new ResizeObserver(() => win.resize()).observe(box)
  win.resize()
  return (values) => {
    u.getData().set(values)
    u.modified()
    mesh.modified()
    render()
  }
}

function canvas(id) {
  const el = byId(id)
  const w = el.clientWidth,
    h = el.clientHeight
  const dpr = window.devicePixelRatio || 1
  if (el.width !== Math.round(w * dpr) || el.height !== Math.round(h * dpr)) {
    el.width = Math.round(w * dpr)
    el.height = Math.round(h * dpr)
  }
  const g = el.getContext('2d')
  g.setTransform(dpr, 0, 0, dpr, 0, 0)
  g.clearRect(0, 0, w, h)
  g.font = (w < 190 ? '10px' : '11px') + ' system-ui'
  const line = (points, color = '#d7e1e9', width = 1, dash = []) => {
    g.beginPath()
    g.strokeStyle = color
    g.lineWidth = width
    g.setLineDash(dash)
    for (const [x, y] of points) g.lineTo(x, y)
    g.stroke()
  }
  const text = (s, x, y, align = 'center', color = '#38566c') => {
    g.textAlign = align
    g.fillStyle = color
    g.fillText(s, x, y)
  }
  return { g, w, h, text, line }
}

function profile(meta, values, height, time) {
  const { w, h, text, line } = canvas('profile')
  const x = (u) => 17 + ((w - 27) * (u + 1)) / 2
  const y = (v) => 21 + (h - 38) * (1 - v / 5)
  for (const p of [0, 1, 2, 3, 4, 5]) {
    line([
      [x(-1), y(p)],
      [x(1), y(p)],
    ])
    if (h > 123 || [0, 2, 5].includes(p)) text(p, 10, y(p) + 3, 'right')
  }
  for (const v of [-1, 0, 1]) {
    line(
      [
        [x(v), y(5)],
        [x(v), y(0)],
      ],
      v === 0 ? '#889fad' : '#d7e1e9',
    )
    text(v < 0 ? '−1' : v, x(v), h - 3)
  }
  text('y (m)', 1, 9, 'left')
  text('x = 4 m', w - 1, 9, 'right')
  line(
    [
      [x(-1), y(height)],
      [x(1), y(height)],
    ],
    '#465866',
    1.3,
    [4, 3],
  )
  const exact = startup(time)
  curves(
    (fn, ...style) =>
      line(
        heights.map((v, j) => [x(fn(j)), y(v)]),
        ...style,
      ),
    (j) => values[meta.cut[j]],
    (j) => exact[j],
    (j) => periodic(heights[j], time),
  )
}

function history(meta, samples, exact, i, probe) {
  const { w, h, g, line, text } = canvas('history')
  const n = meta.probes.length,
    height = meta.probes[probe]
  const per = Math.round(1 / meta.dt)
  const start = Math.max(0, Math.min(meta.frames - 2 * per, (Math.floor(i / per) - 1) * per))
  const frames = Array.from({ length: 2 * per }, (_, j) => start + j)
  const limit = [1, 0.85, 0.65, 0.4, 0.1][probe]
  const x = (j) => 42 + ((w - 57) * (j - start)) / (2 * per)
  const y = (a) => (h - 10) / 2 - (a * (h - 53)) / (2 * limit)
  text('m/s', 2, 10, 'left')
  for (const v of [-limit, 0, limit]) {
    line(
      [
        [x(start), y(v)],
        [w - 15, y(v)],
      ],
      v === 0 ? '#98acba' : '#dde6ed',
    )
    text(v === 0 ? '0' : number(v, 2), 36, y(v) + 3, 'right')
  }
  for (let k = 0; k <= 4; k++) {
    const j = start + (k * per) / 2
    line([
      [x(j), y(limit)],
      [x(j), y(-limit)],
    ])
    text(String(j * meta.dt), x(j), h - 6)
  }
  text('s', w - 1, h - 6, 'right')
  curves(
    (fn, ...style) =>
      line(
        frames.map((j) => [x(j), y(fn(j))]),
        ...style,
      ),
    (j) => samples[j * n + probe],
    (j) => exact[j * n + probe],
    (j) => periodic(height, j * meta.dt),
  )
  line(
    [
      [x(i), y(limit)],
      [x(i), y(-limit)],
    ],
    '#173650',
  )
  if (!shown('simulation')) return
  g.fillStyle = '#15364b'
  g.beginPath()
  g.arc(x(i), y(samples[i * n + probe]), 4, 0, 2 * Math.PI)
  g.fill()
}

async function payload() {
  const index = await fetch('datasets.json', { credentials: 'omit' })
  if (!index.ok) throw Error('The dataset manifest is unavailable')
  const { scene } = (await index.json())['stokes-layer']
  const url = scene.file_id
    ? 'https://girder.math.unistra.fr/api/v1/file/' + scene.file_id + '/download'
    : './data/stokes-layer/' + scene.name
  const response = await fetch(url, { credentials: 'omit' })
  if (!response.ok) throw Error('The velocity series is unavailable')
  const bytes = await response.arrayBuffer()
  if (bytes.byteLength !== scene.size) throw Error('Incomplete field archive')
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
  if (Array.from(digest, (v) => v.toString(16).padStart(2, '0')).join('') !== scene.sha256) {
    throw Error('The field archive checksum differs from the verified data')
  }
  return unzipSync(new Uint8Array(bytes))
}

async function start() {
  byId('status').textContent = 'Loading and checking the velocity series…'
  const parts = await payload()
  const meta = JSON.parse(strFromU8(parts['meta.json']))
  const vel = new Float32Array(parts.velocity.buffer)
  const samples = new Float32Array(parts.probes.buffer)
  const exact = new Float32Array(parts.finite.buffer)
  if (
    meta.nodes !== 561 ||
    meta.frames !== 3200 ||
    meta.dt !== 1 / 80 ||
    meta.cut.length !== 51 ||
    meta.probes.length !== 5 ||
    parts.points.byteLength !== meta.nodes * 12 ||
    parts.cells.byteLength !== 1000 * 16 ||
    vel.length !== meta.nodes * meta.frames ||
    samples.length !== meta.probes.length * meta.frames ||
    exact.length !== samples.length
  )
    throw Error('Incomplete series')
  const slider = byId('frame'),
    select = byId('height')
  for (const [i, y] of meta.probes.entries())
    select.add(new Option('y = ' + y.toFixed(1) + ' m', String(i)))
  select.value = '2'
  slider.max = meta.frames - 1
  const per = Math.round(1 / meta.dt)
  let i = per / 4,
    playing = false,
    stamp = 0,
    fraction = 0,
    timer = 0
  byId('player').hidden = false
  const show = surface(meta, parts)
  const paint = () => {
    slider.value = i
    const values = vel.subarray(i * meta.nodes, (i + 1) * meta.nodes)
    const p = +select.value
    show(values)
    profile(meta, values, meta.probes[p], i * meta.dt)
    history(meta, samples, exact, i, p)
    const probe = i * meta.probes.length + p
    byId('reading').textContent = number(samples[probe]) + ' m/s'
    byId('finiteReading').textContent = number(exact[probe]) + ' m/s'
    byId('periodicReading').textContent = number(periodic(meta.probes[p], i * meta.dt)) + ' m/s'
    byId('time').textContent = number(i * meta.dt) + ' s'
    slider.setAttribute('aria-valuetext', byId('time').textContent)
    byId('counter').textContent = 'Cycle ' + (Math.floor(i / per) + 1) + ' · Step ' + i
    byId('prev').disabled = i === 0
    byId('next').disabled = i === meta.frames - 1
  }
  const pause = () => {
    playing = false
    cancelAnimationFrame(timer)
    byId('play').textContent = 'Play'
  }
  const go = (j) => {
    pause()
    i = Math.max(0, Math.min(meta.frames - 1, j))
    paint()
  }
  function tick(now) {
    if (!playing) return
    fraction += (Math.min(now - stamp, 100) * Number(byId('speed').value)) / (1000 * meta.dt)
    stamp = now
    const advance = Math.floor(fraction)
    fraction -= advance
    if (advance > 0) {
      i = Math.min(meta.frames - 1, i + advance)
      paint()
    }
    if (i === meta.frames - 1) pause()
    else timer = requestAnimationFrame(tick)
  }
  byId('play').onclick = () => {
    if (playing) return pause()
    if (i === meta.frames - 1) i = 0
    playing = true
    byId('play').textContent = 'Pause'
    stamp = performance.now()
    fraction = 0
    timer = requestAnimationFrame(tick)
  }
  byId('first').onclick = () => go(0)
  byId('last').onclick = () => go(meta.frames - per)
  byId('prev').onclick = () => go(i - 1)
  byId('next').onclick = () => go(i + 1)
  slider.oninput = () => go(+slider.value)
  select.onchange = paint
  for (const button of document.querySelectorAll('.keys button')) {
    button.onclick = () => {
      button.setAttribute('aria-pressed', String(!shown(button.id)))
      paint()
    }
  }
  document.addEventListener('visibilitychange', () => {
    if (document.hidden) pause()
  })
  new ResizeObserver(paint).observe(byId('field'))
  byId('status').hidden = true
  paint()
}
start().catch((e) => {
  byId('player').hidden = true
  byId('status').hidden = false
  byId('status').textContent =
    'The velocity player could not start. It needs WebGL, a secure connection and a verified field archive. See the static curves and CSV on the study page.'
  const csv = document.createElement('a')
  csv.href = 'comparison.csv'
  csv.textContent = ' Download the probe comparison (CSV).'
  byId('status').append(csv)
  console.error(e)
})
