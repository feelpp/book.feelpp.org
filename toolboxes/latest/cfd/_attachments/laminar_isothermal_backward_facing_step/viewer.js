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
import { extent, paintScale, annotate } from './plot.js'
import { makeComparison } from './reference.js'

const $ = (id) => document.getElementById(id)
const renderWindow = vtkGenericRenderWindow.newInstance({
  background: [0.886, 0.922, 0.945],
  listenWindowResize: false,
})
renderWindow.setContainer($('view'))
const renderer = renderWindow.getRenderer()
const camera = renderer.getActiveCamera()
const actor = vtkActor.newInstance()
const mapper = vtkMapper.newInstance()
actor.setMapper(mapper)
actor.getProperty().setLighting(false)
actor.getProperty().setEdgeColor(0.1, 0.18, 0.28)
mapper.setUseLookupTableScalarRange(true)
mapper.setColorModeToMapScalars()
mapper.setScalarModeToUsePointFieldData()
mapper.setInterpolateScalarsBeforeMapping(true)
renderer.addActor(actor)
let datasets,
  current,
  compare,
  probe,
  generation = 0,
  preset = 'eddy',
  lut

function refresh() {
  if (!current || !$('canvas').clientWidth) return
  const { run, info, xyz } = current
  const box = extent(run.xr, preset)
  renderWindow.resize()
  const field = $('field').value
  mapper.setColorByArrayName(field)
  const old = lut
  lut = vtkColorTransferFunction.newInstance()
  for (const stop of paintScale(field, current[field], xyz, box)) lut.addRGBPoint(...stop)
  mapper.setLookupTable(lut)
  old?.delete()
  actor.getProperty().setEdgeVisibility($('mesh').checked)
  camera.setParallelProjection(true)
  camera.setPosition(Number($('pan').value), box.midY, 10)
  camera.setFocalPoint(Number($('pan').value), box.midY, 0)
  camera.setViewUp(0, 1, 0)
  camera.setParallelScale(box.height / (2 * box.scale))
  camera.setClippingRange(1, 20)
  renderWindow.getRenderWindow().render()
  annotate(box, info.lines, run, probe)
}

function choose(mode) {
  preset = mode
  for (const node of document.querySelectorAll('button[data-view]'))
    node.setAttribute('aria-pressed', String(node.dataset.view === preset))
  refresh()
}

function url(item) {
  return item.file_id
    ? 'https://girder.math.unistra.fr/api/v1/file/' + item.file_id + '/download'
    : './data/' + item.name
}

async function unpack(run) {
  const response = await fetch(url(run.scene))
  if (!response.ok) throw Error('Could not read the field archive.')
  const raw = await response.arrayBuffer()
  if (raw.byteLength !== run.scene.size) throw Error('Incomplete field archive.')
  const hash = await crypto.subtle.digest('SHA-256', raw)
  const hex = Array.from(new Uint8Array(hash), (v) => v.toString(16).padStart(2, '0')).join('')
  if (hex !== run.scene.sha256) throw Error('Field archive checksum mismatch.')
  const zip = unzipSync(new Uint8Array(raw))
  const info = JSON.parse(strFromU8(zip['info.json']))
  const xyz = new Float32Array(zip['xyz.f32'].slice().buffer)
  const velocity = new Float32Array(zip['velocity.f32'].slice().buffer)
  const pressure = new Float32Array(zip['pressure.f32'].slice().buffer)
  const triangles = new Uint32Array(zip['triangles.u32'].slice().buffer)
  if (
    info.format !== 'step-1' ||
    info.Re_D !== run.rd ||
    info.triangle_count !== run.cells ||
    info.vertices !== pressure.length ||
    xyz.length !== 3 * pressure.length ||
    velocity.length !== xyz.length ||
    triangles.length !== 3 * run.cells
  )
    throw Error('Run or geometry mismatch.')
  const axial = pressure.map((_, i) => velocity[3 * i] / run.mean)
  const speed = pressure.map((_, i) => Math.hypot(velocity[3 * i], velocity[3 * i + 1]))
  return { run, info, xyz, triangles, axial, speed, pressure }
}

function bind(data) {
  const cells = new Uint32Array(data.run.cells * 4)
  for (let i = 0; i < data.run.cells; i++) {
    cells[i * 4] = 3
    cells.set(data.triangles.subarray(3 * i, 3 * i + 3), 4 * i + 1)
  }
  const poly = vtkPolyData.newInstance()
  poly.getPoints().setData(data.xyz, 3)
  poly.getPolys().setData(cells)
  for (const name of ['axial', 'speed', 'pressure']) {
    poly.getPointData().addArray(vtkDataArray.newInstance({ name, values: data[name] }))
  }
  mapper.setInputData(poly)
  current?.poly.delete()
  current = { ...data, poly }
}

async function load() {
  const turn = ++generation
  const key = $('run').value
  const run = datasets[key]
  $('canvas').hidden = true
  $('details').hidden = true
  for (const id of ['rd', 'rs', 'cells', 'xr']) $(id).textContent = '—'
  $('status').textContent = 'Loading the stationary fields…'
  try {
    const data = await unpack(run)
    if (turn !== generation) return
    bind(data)
    $('rd').textContent = Number(run.rd.toFixed(2))
    $('rs').textContent = run.rs.toFixed(2)
    $('cells').textContent = run.cells.toLocaleString('en-US')
    $('xr').textContent = run.xr.toFixed(3)
    $('note').textContent = run.reference
      ? 'Reported length ' +
        run.reference.toFixed(2) +
        ' S. The computed value differs by ' +
        (100 * (run.xr / run.reference - 1)).toFixed(2) +
        '%.'
      : run.rd === 1095
        ? 'Select Upper wall to see the second reverse-flow region. This is a steady 2D estimate.'
        : 'The red dot marks the first floor reattachment from the solver probes. Select Reattachment to inspect the wall.'
    compare?.(key)
    $('command').textContent = 'fpp run fluid ' + key
    for (const id of ['archive', 'scene', 'recipe', 'figure']) $(id).href = url(run[id])
    $('canvas').hidden = false
    $('details').hidden = false
    $('status').textContent = ''
    history.replaceState(null, '', '#' + key)
    refresh()
  } catch (error) {
    if (turn !== generation) return
    $('status').textContent =
      'The selected view is unavailable. Use the profiles and results table in the manual.'
    console.error(error)
  }
}

async function start() {
  const response = await fetch('./datasets.json')
  if (!response.ok) throw Error('Result listing unavailable.')
  datasets = await response.json()
  try {
    compare = await makeComparison(datasets, (point, recenter) => {
      probe = point
      if (recenter) {
        $('pan').value = point.x
        choose(null)
      }
    })
  } catch {
    $('comparison').textContent =
      'The measurements are unavailable. See the profile plots in the manual.'
  }
  for (const [key, run] of Object.entries(datasets)) $('run').add(new Option(run.title, key))
  const query = location.hash.slice(1)
  $('run').value = Object.hasOwn(datasets, query) ? query : 'step-389-2-profile'
  $('run').disabled = false
  $('run').onchange = load
  for (const key of ['mesh', 'lines', 'field']) $(key).onchange = refresh
  for (const button of document.querySelectorAll('button[data-view]'))
    button.onclick = () => choose(button.dataset.view)
  $('pan').oninput = () => choose(null)
  // Match the manual's same-origin iframe to its content after each zoom.
  // Leave the standalone view and any unrelated embed alone.
  let previousWidth
  new ResizeObserver(([entry]) => {
    if (entry.contentRect.width !== previousWidth) {
      previousWidth = entry.contentRect.width
      refresh()
    }
    const host = window.frameElement
    if (host?.dataset.stepViewer === 'true' && !$('details').hidden) {
      host.style.height = Math.ceil(entry.target.getBoundingClientRect().height + 2) + 'px'
    }
  }).observe(document.querySelector('main'))
  await load()
}
start().catch((error) => {
  $('status').textContent =
    'The result listing is unavailable. Use the static figures in the manual.'
  console.error(error)
})
