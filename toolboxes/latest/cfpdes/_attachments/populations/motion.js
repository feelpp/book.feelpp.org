// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only
// Display one recorded P1 field per species. Only the nodal arrays change on a time step.
import {
  vtkActor,
  vtkMapper,
  vtkColorTransferFunction,
  vtkGenericRenderWindow,
  vtkDataArray,
  vtkPolyData,
  unzipSync,
  strFromU8,
} from './vtk-modules.js'

const runs = [
  {
    id: 'predator-waves',
    name: 'Patterns · h 8 · Δt 0.5',
    file: '6b21e6902db54981c18bbb85',
    sha256: 'f116f0d9ec383af0945e8e84574dbd8b7cf5c30f0602d62991f18d040452f7b8',
    frames: 251,
    size: 5497823,
  },
  {
    id: 'predator-h8-dt025',
    name: 'Cross-check · h 8 · Δt 0.25',
    file: '6b21e68f2db54981c18bbb67',
    sha256: 'dc5cd7e7896256e623c266b117400f1c4786ece7d813572021f8b4babdfff692',
    frames: 101,
    size: 2162607,
  },
  {
    id: 'predator-h5-dt05',
    name: 'Cross-check · h 5 · Δt 0.5',
    file: '6b21e68f2db54981c18bbb58',
    sha256: '2eb1ce1d8acf7b0d6fabb9b0dad2f1f55359d373c1b0820adf4bd3f2a21325fb',
    frames: 51,
    size: 2774110,
  },
  {
    id: 'predator-pilot',
    name: 'Early growth · h 5 · Δt 0.25',
    file: '6b21e6902db54981c18bbb76',
    sha256: '85149d2f9afb0c442bfeaf4684bf42239e231e617f3a0cb96e7f577ce4b6cab5',
    frames: 101,
    size: 5365844,
  },
]

const $ = (id) => document.getElementById(id)
const check = (ok) => {
  if (!ok) throw new Error('Invalid field series')
}
const params = new URLSearchParams(location.search)
if (window.top !== window.self) document.documentElement.classList.add('embed')
const hues = [
  ['#14244e', '#184d88', '#137a96', '#159f99', '#4ac68c', '#b2df69', '#f9ed75'],
  ['#201644', '#51225e', '#8f3064', '#c94552', '#ed7542', '#fbb54d', '#fff08a'],
]
const tick = (x) => String(+x.toPrecision(3))
// The same two palettes and ranges apply to every saved time and every mesh.
const ranges = [
  [0.01, 0.69],
  [0.06, 1.25],
]
const graph = $('chart')
let info,
  values,
  idx = 0,
  playing = false,
  stamp,
  first,
  version = 0,
  raf = 0,
  chartRect
const panels = []
function view(id, j) {
  const element = $(id)
  const win = vtkGenericRenderWindow.newInstance({
    background: [1, 1, 1],
    listenWindowResize: false,
  })
  win.setContainer(element)
  const ren = win.getRenderer()
  const actor = vtkActor.newInstance(),
    mapper = vtkMapper.newInstance()
  actor.setMapper(mapper)
  actor.getProperty().setLighting(false)
  actor.getProperty().setEdgeColor(0.1, 0.14, 0.2)
  ren.addActor(actor)
  const cam = ren.getActiveCamera()
  cam.setParallelProjection(true)
  cam.setFocalPoint(200, 200, 0)
  cam.setPosition(200, 200, 800)
  cam.setViewUp(0, 1, 0)
  cam.setParallelScale(200)
  cam.setClippingRange(1, 1600)
  mapper.setUseLookupTableScalarRange(true)
  mapper.setColorModeToMapScalars()
  mapper.setScalarModeToUsePointFieldData()
  mapper.setColorByArrayName('Density')
  $('s' + id).style.background =
    'linear-gradient(90deg,' + hues[j].join(',') + ')'
  const draw = () => win.getRenderWindow().render()
  let data
  const init = (xyz, faces) => {
    const mesh = vtkPolyData.newInstance()
    mesh.getPoints().setData(xyz, 3)
    mesh.getPolys().setData(faces)
    data = vtkDataArray.newInstance({
      name: 'Density',
      values: new Float32Array(info.nodes),
    })
    mesh.getPointData().addArray(data)
    mapper.setInputData(mesh)
    const [lo, hi] = ranges[j]
    check(hi > lo)
    const colors = vtkColorTransferFunction.newInstance()
    hues[j].forEach((col, i) =>
      colors.addRGBPoint(
        lo + ((hi - lo) * i) / (hues[j].length - 1),
        ...col
          .slice(1)
          .match(/../g)
          .map((x) => parseInt(x, 16) / 255),
      ),
    )
    mapper.setLookupTable(colors)
    $('t' + id).replaceChildren(
      ...[lo, (lo + hi) / 2, hi].map((x) => {
        const cell = document.createElement('span')
        cell.textContent = tick(x)
        return cell
      }),
    )
    win.resize()
  }
  const paint = () => {
    const k = info.nodes * (idx * 2 + j)
    data.getData().set(values.subarray(k, k + info.nodes))
    data.modified()
    mapper.getInputData().modified()
    $('m' + id).textContent = 'Mean ' + info.means[idx][j].toFixed(4)
    draw()
  }
  const size = () => {
    if (info) {
      win.resize()
      draw()
    }
  }
  new ResizeObserver(size).observe(element)
  return {
    init,
    paint,
    edge: (on) => {
      actor.getProperty().setEdgeVisibility(on)
      draw()
    },
  }
}
function chart() {
  if (!info) return
  const { width: w, height: h } = graph.getBoundingClientRect()
  if (!w || !h) return
  const dpr = window.devicePixelRatio || 1
  graph.width = Math.round(w * dpr)
  graph.height = Math.round(h * dpr)
  const g = graph.getContext('2d')
  g.scale(dpr, dpr)
  const range = info.means.flat(),
    a = Math.floor(Math.min(...range) * 10) / 10,
    b = Math.ceil(Math.max(...range) * 10) / 10
  const left = 34,
    right = w - 15
  chartRect = { left, right }
  const x = (t) => left + ((right - left) * t) / info.until
  const y = (v) => 14 + ((h - 40) * (b - v)) / (b - a)
  g.font = '11px system-ui'
  g.textAlign = 'right'
  g.textBaseline = 'middle'
  for (let i = 0; i < 5; i++) {
    const v = a + ((b - a) * i) / 4
    g.fillStyle = '#49677b'
    g.fillText(tick(v), left - 5, y(v))
    g.beginPath()
    g.moveTo(left, y(v))
    g.lineTo(right, y(v))
    g.strokeStyle = '#d5e0e7'
    g.stroke()
  }
  g.textAlign = 'center'
  for (let i = 0; i <= 5; i++)
    g.fillText(String((info.until * i) / 5), x((info.until * i) / 5), h - 11)
  const xx = x(info.times[idx])
  g.beginPath()
  g.moveTo(xx, 7)
  g.lineTo(xx, h - 21)
  g.strokeStyle = '#455a6b'
  g.stroke()
  for (let j = 0; j < 2; j++) {
    const col = j ? '#b14a21' : '#007b73'
    g.strokeStyle = col
    g.lineWidth = 1.8
    g.beginPath()
    info.means.forEach((v, i) => {
      g.lineTo(x(info.times[i]), y(v[j]))
    })
    g.stroke()
    g.beginPath()
    g.arc(xx, y(info.means[idx][j]), 4.1, 0, Math.PI * 2)
    g.fillStyle = col
    g.fill()
    g.strokeStyle = '#fff'
    g.lineWidth = 1.2
    g.stroke()
  }
}
function frame(i, force = false) {
  const n = info.frames
  const k = Math.max(0, Math.min(n - 1, Math.round(i)))
  if (k === idx && !force) return
  idx = k
  $('time').value = idx
  $('time').setAttribute('aria-valuetext', 't = ' + info.times[idx])
  $('timestamp').textContent = 't = ' + info.times[idx] + ' / ' + info.until
  $('frame').textContent = 'Frame ' + (idx + 1) + ' of ' + n
  for (const p of panels) p.paint()
  chart()
}
function pause() {
  playing = false
  cancelAnimationFrame(raf)
  $('play').textContent = 'Play'
}
function play() {
  if (playing) {
    pause()
    return
  }
  if (idx === info.frames - 1) frame(0)
  playing = true
  $('play').textContent = 'Pause'
  stamp = performance.now()
  first = info.times[idx]
  function step(now) {
    if (!playing) return
    const t = first + ((now - stamp) / 1000) * Number($('speed').value)
    frame(Math.floor(t / info.times[1]))
    if (idx === info.frames - 1) {
      pause()
      return
    }
    raf = requestAnimationFrame(step)
  }
  raf = requestAnimationFrame(step)
}
// Carry the selected model time across meshes, even when output intervals differ.
let modelTime = 210
let active
async function load(id) {
  if (info) modelTime = info.times[idx]
  active?.abort()
  active = new AbortController()
  $('fallback').hidden = true
  const key = ++version
  pause()
  info = null
  $('display').hidden = true
  $('status').hidden = false
  $('status').textContent = 'Loading the two fields…'
  try {
    const run = runs.find((r) => r.id === id)
    check(run)
    const url =
      'https://girder.math.unistra.fr/api/v1/file/' + run.file + '/download'
    const response = await fetch(url, {
      signal: active.signal,
      credentials: 'omit',
    })
    check(response.ok)
    const buf = new Uint8Array(await response.arrayBuffer())
    check(buf.length === run.size)
    const hash = new Uint8Array(await crypto.subtle.digest('SHA-256', buf))
    check(
      Array.from(hash, (b) => b.toString(16).padStart(2, '0')).join('') ===
        run.sha256,
    )
    if (key !== version) return
    let bytes = 32000000
    const files = unzipSync(buf, {
      filter: (f) => {
        bytes -= f.originalSize
        return bytes >= 0
      },
    })
    const meta = JSON.parse(strFromU8(files['meta.json']))
    const n = meta.nodes,
      m = meta.triangles
    check(
      meta.frames === run.frames &&
        meta.frames === meta.times.length &&
        meta.means.length === meta.frames,
    )
    check(meta.times.every((t, i) => t === i * meta.dt * meta.export_stride))
    const xyz = new Float32Array(files['xyz.f32'].buffer)
    const triangles = new Uint32Array(files['triangles.u32'].buffer)
    const both = new Float32Array(files['fields.f32'].buffer)
    check(
      both.length === 2 * n * meta.frames &&
        xyz.length === 3 * n &&
        triangles.length === 3 * m,
    )
    check(both.every(Number.isFinite) && triangles.every((x) => x < n))
    const faces = new Uint32Array(m * 4)
    for (let i = 0; i < m; i++) {
      faces[4 * i] = 3
      faces.set(triangles.subarray(i * 3, i * 3 + 3), 4 * i + 1)
    }
    $('display').hidden = false
    $('status').hidden = true
    $('download').href = id + '/samples.csv'
    $('download').download = id + '.csv'
    $('details').textContent =
      n.toLocaleString('en-US') +
      ' nodes · ' +
      m.toLocaleString('en-US') +
      ' triangles · Δt = ' +
      meta.dt +
      ' · VTK.js'
    if (!panels.length) panels.push(view('u', 0), view('v', 1))
    info = meta
    values = both
    for (const p of panels) p.init(xyz, faces)
    $('time').max = info.frames - 1
    frame(modelTime / (info.dt * info.export_stride), true)
  } catch (e) {
    if (key !== version) return
    info = null
    $('fallback').hidden = false
    $('display').hidden = true
    $('status').hidden = false
    $('status').textContent =
      'The interactive fields could not load. Check the connection and WebGL. The reference image shows the Patterns run.'
    console.error(e)
  }
}
for (const run of runs) $('dataset').add(new Option(run.name, run.id))
$('dataset').onchange = () => load($('dataset').value)
$('time').oninput = () => {
  pause()
  frame(Number($('time').value))
}
$('play').onclick = play
$('first').onclick = () => {
  pause()
  frame(0)
}
$('last').onclick = () => {
  pause()
  frame(info.frames - 1)
}
$('prev').onclick = () => {
  pause()
  frame(idx - 1)
}
$('next').onclick = () => {
  pause()
  frame(idx + 1)
}
$('speed').onchange = () => {
  if (playing) {
    pause()
    play()
  }
}
$('mesh').onclick = () => {
  const on = $('mesh').getAttribute('aria-pressed') === 'false'
  $('mesh').setAttribute('aria-pressed', String(on))
  panels.forEach((p) => p.edge(on))
}
graph.onclick = (e) => {
  pause()
  frame(
    ((e.offsetX - chartRect.left) / (chartRect.right - chartRect.left)) *
      (info.frames - 1),
  )
}
document.addEventListener('visibilitychange', () => {
  if (document.hidden) pause()
})
new ResizeObserver(chart).observe(graph)
if (runs.some((r) => r.id === params.get('run')))
  $('dataset').value = params.get('run')
load($('dataset').value)
