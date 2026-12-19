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

const $ = (id) => document.getElementById(id)
const fmt = (v, places = 3) =>
  (Math.abs(v) < 0.5 * 10 ** -places ? 0 : v).toFixed(places).replace('-', '−')
const NS = 'http://www.w3.org/2000/svg'
const runs = Array.from($('runs').querySelectorAll('button'))
const cache = new Map()
const colours = {
  u: ['#145b94', '#f4f6ef', '#ffcf69', '#ef813c', '#a32f3f'],
  speed: ['#162c6a', '#217dad', '#21aa9d', '#a9d85d', '#fee862'],
  pressure: ['#263e8c', '#438bbb', '#f2f6f7', '#eb8742', '#9f2943'],
}
const ticks = {
  u: [-0.15, 0, 0.5, 1, 1.5],
  speed: [0, 0.375, 0.75, 1.125, 1.5],
  pressure: [-0.6, -0.3, 0, 0.5, 1],
}
const ink = '#193854',
  pink = '#9c1e4c',
  teal = '#007c83'
let datasets,
  active,
  plot,
  requested,
  zoom = false
let scene,
  renderWidth = 0

function svg(parent, tag, attrs, text) {
  const node = document.createElementNS(NS, tag)
  for (const [key, value] of Object.entries(attrs)) node.setAttribute(key, value)
  if (text !== undefined) node.textContent = text
  parent.append(node)
  return node
}

function path(parent, d, stroke, width = 1, extra = {}) {
  return svg(parent, 'path', { d, fill: 'none', stroke, 'stroke-width': width, ...extra })
}

function point(parent, x, y, fill, r = 4) {
  return svg(parent, 'circle', { cx: x, cy: y, r, fill, stroke: 'white', 'stroke-width': 1.4 })
}

function text(parent, x, y, line, fill = ink, anchor = 'middle') {
  return svg(parent, 'text', { x, y, fill, 'text-anchor': anchor, 'font-size': 11 }, line)
}

function sceneURL(asset) {
  return asset.file_id
    ? 'https://girder.math.unistra.fr/api/v1/file/' + asset.file_id + '/download'
    : './data/' + asset.name
}

async function load(id, entry) {
  const { scene: asset } = entry
  const response = await fetch(sceneURL(asset), { credentials: 'omit' })
  if (!response.ok) throw Error('Field data unavailable')
  const bytes = await response.arrayBuffer()
  if (bytes.byteLength !== asset.size) throw Error('Incomplete field archive')
  const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', bytes))
  if (Array.from(digest, (x) => x.toString(16).padStart(2, '0')).join('') !== asset.sha256)
    throw Error('Unexpected field archive')
  const raw = unzipSync(new Uint8Array(bytes))
  const meta = JSON.parse(strFromU8(raw['run.json']))
  const { profile, dim, cells, xr } = meta
  if (
    meta.selector !== id ||
    dim !== entry.dim ||
    cells !== entry.cells ||
    !Number.isFinite(xr) ||
    !Number.isFinite(entry.xr) ||
    Math.abs(entry.xr - xr) > 1e-6 ||
    profile.length !== 491 ||
    !Number.isFinite(meta.wall) ||
    (entry.wall !== undefined && Math.abs(entry.wall - meta.wall) > 1e-6)
  )
    throw Error('Wrong run or incomplete profile')
  let crossing
  for (const [j, [x, u]] of profile.entries()) {
    if (!Number.isFinite(x) || !Number.isFinite(u) || Math.abs(x - 0.05 - 0.01 * j) > 1e-6)
      throw Error('Invalid floor coordinates')
    if (!j) continue
    const [xa, ua] = profile[j - 1]
    if (ua < 0 && u >= 0) crossing = xa - (ua * (x - xa)) / (u - ua)
  }
  if (!Number.isFinite(crossing) || Math.abs(crossing - xr) > 1e-6) throw Error('Inconsistent crossing')
  const xyz = new Float32Array(raw.xyz.buffer),
    velocity = new Float32Array(raw.velocity.buffer)
  const pressure = new Float32Array(raw.pressure.buffer),
    polys = new Uint32Array(raw.polys.buffer)
  const n = pressure.length
  if (
    !n ||
    xyz.length !== 3 * n ||
    velocity.length !== 3 * n ||
    !polys.length ||
    polys.length % 4 ||
    ![xyz, velocity, pressure].every((a) => a.every(Number.isFinite)) ||
    !polys.every((p, i) => (i % 4 ? p < n : p === 3))
  )
    throw Error('Invalid field arrays')
  const u = new Float32Array(n),
    speed = new Float32Array(n)
  for (let i = 0; i < n; ++i) {
    if (Math.abs(xyz[i * 3 + 2] - (dim === 3 ? 0.5 : 0)) > 1e-5) throw Error('Wrong section plane')
    u[i] = velocity[3 * i]
    speed[i] = Math.hypot(u[i], velocity[3 * i + 1], velocity[3 * i + 2])
  }
  let area = 0
  for (let k = 0; k < polys.length; k += 4) {
    const a = polys[k + 1] * 3,
      b = polys[k + 2] * 3,
      c = polys[k + 3] * 3
    area +=
      Math.abs(
        (xyz[b] - xyz[a]) * (xyz[c + 1] - xyz[a + 1]) - (xyz[b + 1] - xyz[a + 1]) * (xyz[c] - xyz[a]),
      ) / 2
  }
  if (Math.abs(area - 11) > 1e-4) throw Error('Incomplete step section')
  return { meta, xyz, polys, velocity, pressure, u, speed }
}

// Keep one WebGL context across all cases, with point fields on the exported section.
function createScene() {
  const view = vtkGenericRenderWindow.newInstance({
    listenWindowResize: false,
    background: [0.933, 0.952, 0.968],
  })
  view.setContainer($('surface'))
  view.getInteractor().unbindEvents()
  const ren = view.getRenderer()
  const camera = ren.getActiveCamera()
  camera.setParallelProjection(true)
  camera.setViewUp(0, 1, 0)
  camera.setClippingRange(1, 30)
  const actor = vtkActor.newInstance()
  const mapper = vtkMapper.newInstance()
  actor.setMapper(mapper)
  actor.getProperty().setLighting(false)
  actor.getProperty().setEdgeColor(0.15, 0.26, 0.35)
  ren.addActor(actor)
  mapper.setScalarModeToUsePointFieldData()
  mapper.setColorModeToMapScalars()
  mapper.setUseLookupTableScalarRange(true)
  mapper.setInterpolateScalarsBeforeMapping(true)
  const lut = vtkColorTransferFunction.newInstance()
  mapper.setLookupTable(lut)
  let mesh
  return {
    setData(data) {
      const previous = mesh
      mesh = vtkPolyData.newInstance()
      mesh.getPoints().setData(data.xyz, 3)
      mesh.getPolys().setData(data.polys)
      for (const name of Object.keys(ticks)) {
        const values = data[name]
        mesh.getPointData().addArray(vtkDataArray.newInstance({ name, values }))
      }
      mapper.setInputData(mesh)
      if (previous) previous.delete()
    },
    draw(frame) {
      const name = $('field').value
      const palette = colours[name]
      lut.removeAllPoints()
      const stops = [...ticks[name]]
      for (const value of active[name]) {
        if (value < stops[0]) stops[0] = Math.floor(value * 10) / 10
        if (value > stops[4] + 1e-6) stops[4] = Math.ceil(value * 10) / 10
      }
      const legend = $('legend')
      legend.style.setProperty('--gradient', 'linear-gradient(to right,' + palette.join(',') + ')')
      legend.replaceChildren()
      palette.forEach((hex, i) => {
        lut.addRGBPoint(
          stops[i],
          ...hex
            .slice(1)
            .match(/../g)
            .map((c) => parseInt(c, 16) / 255),
        )
        const label = document.createElement('span')
        label.textContent = String(stops[i]).replace('-', '−')
        legend.append(label)
      })
      mapper.setColorByArrayName(name)
      actor.getProperty().setEdgeVisibility($('mesh').checked)
      const x = frame.x0 + frame.w / 2,
        y = frame.y0 + frame.h / 2
      camera.setFocalPoint(x, y, 0)
      camera.setPosition(x, y, 12)
      camera.setParallelScale(frame.h / 2)
      view.resize()
      view.getRenderWindow().render()
    },
  }
}

// Barycentric interpolation of the in-plane vectors on a regular display lattice.
// Trim to fluid cells by testing the exported triangles, including the 3D slice.
function arrowGrid({ xyz, polys, velocity }, frame, pixels) {
  const cols = Math.max(1, Math.floor(pixels / 30))
  const dx = frame.w / cols
  const result = new Map()
  for (let q = 0; q < polys.length; q += 4) {
    const i = polys[q + 1] * 3,
      j = polys[q + 2] * 3,
      k = polys[q + 3] * 3
    const ax = xyz[i],
      ay = xyz[i + 1],
      bx = xyz[j],
      by = xyz[j + 1],
      cx = xyz[k],
      cy = xyz[k + 1]
    const det = (by - cy) * (ax - cx) + (cx - bx) * (ay - cy)
    if (Math.abs(det) < 1e-14) continue
    const xmin = Math.max(0, Math.ceil((Math.min(ax, bx, cx) - frame.x0) / dx - 0.5))
    const xmax = Math.min(cols - 1, Math.floor((Math.max(ax, bx, cx) - frame.x0) / dx - 0.5))
    const ymin = Math.max(0, Math.ceil((Math.min(ay, by, cy) - frame.y0) / dx - 0.5))
    const ymax = Math.min(
      Math.floor(frame.h / dx - 0.9),
      Math.floor((Math.max(ay, by, cy) - frame.y0) / dx - 0.5),
    )
    for (let r = ymin; r <= ymax; r++)
      for (let c = xmin; c <= xmax; c++) {
        const x = frame.x0 + (c + 0.5) * dx,
          y = frame.y0 + (r + 0.5) * dx
        const a = ((by - cy) * (x - cx) + (cx - bx) * (y - cy)) / det
        const b = ((cy - ay) * (x - cx) + (ax - cx) * (y - cy)) / det
        if (a < -1e-7 || b < -1e-7 || a + b > 1.0000001) continue
        const component = (d) =>
          a * velocity[i + d] + b * velocity[j + d] + (1 - a - b) * velocity[k + d]
        const u = component(0),
          v = component(1),
          speed = Math.hypot(u, v)
        if (speed > 1e-5) result.set(r * cols + c, { x, y, u: u / speed, v: v / speed })
      }
  }
  return result.values()
}

function drawField() {
  const host = $('viewport'),
    root = $('flow')
  const W = host.clientWidth,
    H = host.clientHeight
  const span = zoom ? Math.max(3.2, active.meta.xr + 0.61) : 6
  const frame = { x0: zoom ? -0.1 : -1, y0: -1, w: span, h: (span * H) / W }
  const x = (t) => ((t - frame.x0) * W) / span,
    y = (t) => H - ((t + 1) * W) / span
  scene.draw(frame)
  $('viewport').setAttribute(
    'aria-label',
    $('field').selectedOptions[0].textContent +
      ' · ' +
      $('caption').textContent +
      (zoom ? ' · Detail below the step' : ' · Full domain'),
  )
  document.querySelector('.direction').hidden = !$('arrows').checked
  root.replaceChildren()
  root.setAttribute('viewBox', '0 0 ' + W + ' ' + H)
  if ($('arrows').checked) {
    let lines = ''
    for (const a of arrowGrid(active, frame, W)) {
      if (x(a.x) < x(0) + 7 && y(a.y) > y(0) - 7) continue
      const tx = x(a.x) + 7 * a.u,
        ty = y(a.y) - 7 * a.v
      lines += 'M' + (tx - 14 * a.u) + ' ' + (ty + 14 * a.v) + 'L' + tx + ' ' + ty
      lines += 'l' + (-4 * a.u + 3 * a.v) + ' ' + (4 * a.v + 3 * a.u) + 'M' + tx + ' ' + ty
      lines += 'l' + (-4 * a.u - 3 * a.v) + ' ' + (4 * a.v - 3 * a.u)
    }
    path(root, lines, 'white', 3.3, { 'stroke-opacity': 0.78 })
    path(root, lines, '#102d44', 1.45)
  }
  const wall = 'M0 ' + y(0) + 'H' + x(0) + 'V' + y(-1) + 'H' + W
  path(root, wall, ink, 2.4)
  if (!zoom && W > 360) {
    text(root, x(-0.5), y(-0.5) + 3, 'Step', '#5a6f81')
  }
  path(root, 'M' + x(0.05) + ' ' + y(-0.98) + 'H' + Math.min(W, x(4.95)), ink, 1, {
    'stroke-dasharray': '3 3',
  })
  const cross = x(active.meta.xr),
    base = y(-0.98)
  path(root, 'M' + cross + ' ' + base + 'v-25', pink, 1.8)
  point(root, cross, base, pink)
  svg(root, 'rect', {
    x: cross - 14,
    y: base - 38,
    width: 28,
    height: 16,
    rx: 4,
    fill: 'white',
    opacity: 0.93,
  })
  text(root, cross, base - 26, 'xᵣ', pink)
  const selected = point(root, 0, base, teal)
  return (sample) => {
    selected.setAttribute('cx', x(sample))
    selected.setAttribute(
      'visibility',
      x(sample) > W || Math.abs(x(sample) - cross) < 5 ? 'hidden' : 'visible',
    )
  }
}

function drawProfile() {
  const root = $('profile'),
    w = root.clientWidth,
    h = root.clientHeight
  const { xr, profile } = active.meta
  const x = (t) => 41 + ((w - 52) * (t - 0.05)) / 4.9
  const y = (u) => 12 + ((h - 39) * (0.05 - u)) / 0.08
  root.replaceChildren()
  root.setAttribute('viewBox', '0 0 ' + w + ' ' + h)
  svg(root, 'rect', { x: 41, y: 12, width: w - 52, height: h - 39, fill: 'white' })
  svg(root, 'rect', { x: 41, y: y(0), width: w - 52, height: y(-0.03) - y(0), fill: '#dcecf9' })
  for (const u of [-0.02, 0, 0.02, 0.04]) {
    path(root, 'M41 ' + y(u) + 'H' + (w - 11), u === 0 ? '#657e92' : '#ccdce8')
    text(root, 37, y(u) + 4, u === 0 ? '0' : fmt(u, 2), '#365268', 'end')
  }
  for (const t of [1, 2, 3, 4]) {
    path(root, 'M' + x(t) + ' 12V' + (h - 27), '#d9e3eb')
    text(root, x(t), h - 10, t)
  }
  text(root, 41, h - 10, '0.05', ink, 'start')
  text(root, w - 11, h - 10, '4.95', ink, 'end')
  text(root, 4, 12, 'u', ink, 'start')
  text(root, w - 11, 10, 'x/S', ink, 'end')
  path(root, profile.map(([t, u], i) => (i ? 'L' : 'M') + x(t) + ' ' + y(u)).join(''), ink, 2.15)
  path(root, 'M' + x(xr) + ' 12V' + (h - 27), pink, 1.4, { 'stroke-dasharray': '4 3' })
  point(root, x(xr), y(0), pink)
  text(root, x(xr) + 6, 23, 'xᵣ', pink, 'start')
  const guide = path(root, '', teal, 1.2)
  const dot = point(root, 0, 0, teal)
  return (t, u) => {
    guide.setAttribute('d', 'M' + x(t) + ' ' + (h - 27) + 'V' + y(u))
    dot.setAttribute('cx', x(t))
    dot.setAttribute('cy', y(u))
  }
}

function update() {
  if (!active || !plot) return
  const [x, u] = active.meta.profile[Number($('sample').value)]
  plot.trace(x, u)
  plot.overlay(x)
  const line = 'x/S = ' + fmt(x, 2) + '  ·  u = ' + fmt(u, Math.abs(u) < 1e-5 ? 7 : 5)
  $('sample').setAttribute('aria-valuetext', line)
  $('value').textContent = line
}

function draw() {
  if (!active || $('study').hidden || !$('viewport').clientWidth) return
  renderWidth = $('viewport').clientWidth
  plot = { overlay: drawField(), trace: drawProfile() }
  update()
}

async function show(id) {
  requested = id
  $('status').hidden = false
  $('status').textContent = 'Loading and checking the selected field…'
  $('study').hidden = true
  $('xr').textContent = '—'
  $('download').hidden = true
  for (const button of runs) button.setAttribute('aria-pressed', String(button.value === id))
  try {
    if (!datasets) {
      const response = await fetch('datasets.json', { credentials: 'omit' })
      if (!response.ok) throw Error('Missing dataset index')
      datasets = await response.json()
    }
    if (id !== requested) return
    const entry = datasets[id]
    $('download').href = sceneURL(entry.scene)
    if (!cache.has(id)) cache.set(id, load(id, entry))
    const data = await cache.get(id)
    if (id !== requested) return
    active = data
    const { dim, cells, xr, profile } = active.meta
    $('caption').textContent =
      (dim === 3 ? '3D · midplane at z/S = 0.5' : '2D · full section') +
      ' · ' +
      cells.toLocaleString('en-US') +
      (dim === 3 ? ' tetrahedra' : ' triangles')
    $('xr').textContent = fmt(xr, 4)
    $('crossing').textContent = 'xᵣ/S = ' + fmt(xr, 4)
    $('wall').textContent = 'x/S ≈ ' + fmt(active.meta.wall, 4)
    $('sample').max = profile.length - 1
    $('sample').value = profile.reduce((best, p, i) => (p[1] < profile[best][1] ? i : best), 0)
    $('study').hidden = false
    $('status').hidden = true
    scene ??= createScene()
    scene.setData(active)
    draw()
  } catch (e) {
    cache.delete(id)
    if (id !== requested) return
    active = null
    $('study').hidden = true
    $('status').hidden = false
    $('status').textContent =
      'This view could not load. Use another mesh or see the static results on the study page.'
    $('download').hidden = !datasets?.[id]?.scene
    console.error(e)
  }
}

for (const button of runs) button.onclick = () => show(button.value)
for (const name of ['mesh', 'arrows', 'field']) $(name).onchange = draw
$('detail').onclick = () => {
  zoom = !zoom
  $('detail').setAttribute('aria-pressed', String(zoom))
  $('detail').textContent = zoom ? 'Full domain' : 'Zoom under step'
  draw()
}
$('sample').oninput = update
$('locate').onclick = () => {
  if (!active) return
  const { xr, profile } = active.meta
  $('sample').value = Math.round((xr - profile[0][0]) / 0.01)
  update()
}
$('profile').onclick = (e) => {
  const box = $('profile').getBoundingClientRect()
  $('sample').value = Math.round((490 * (e.clientX - box.left - 41)) / (box.width - 52))
  update()
}
new ResizeObserver(() => {
  if ($('viewport').clientWidth !== renderWidth) draw()
}).observe($('viewport'))
show(runs[0].value)
