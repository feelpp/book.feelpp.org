// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only
import {
  vtkActor, vtkMapper, vtkColorTransferFunction, vtkGenericRenderWindow,
  vtkDataArray, vtkPolyData, unzipSync, strFromU8,
} from '../../../cfpdes/_attachments/populations/vtk-modules.js'
import { curl } from './vorticity.js'

const $ = (id) => document.getElementById(id)
const palette = ['#23134d', '#254996', '#067f9b', '#29b89d', '#a9db74', '#ffe063']
const datasets = {
  cfd1: ['CFD1 · Re = 20', [['Original grid', 'cfd1'], ['Finer grid', 'cfd1-fine']]],
  cfd2: ['CFD2 · Re = 100', [['Adapted grid', 'cfd2'], ['Finer grid', 'cfd2-fine']]],
  cfd3: ['CFD3', [
    ['Inlet ramp', 'cfd3-start'],
    ['Wake · Δt = 0.01 s', 'cfd3'],
    ['Wake · Δt = 0.005 s', 'cfd3-dt005'],
  ]],
}
// Span both resolutions, so the same colour represents the same physical value.
const ranges = {
  cfd1: { Speed: [0, 0.42], 'Horizontal velocity': [-0.006, 0.41], Pressure: [-1, 150] },
  cfd2: { Speed: [0, 2.15], 'Horizontal velocity': [-0.2, 2.1], Pressure: [-1050, 1950] },
  cfd3: { Speed: [0, 4.5], 'Horizontal velocity': [-1.25, 4.25], Pressure: [-5000, 7500] },
}
const number = (x) => Number(x.toPrecision(5)).toString().replace('-', '−')
const typed = (data, Type) => new Type(data.buffer, data.byteOffset, data.byteLength / 4)

async function fieldArchive(key, records) {
  const remote = key === 'cfd3' || key === 'cfd3-dt005'
  let url = key + '.fields.zip'
  let record
  if (remote) {
    record = records['turek-' + key]
    // An offline preview can keep verified field archives next to the manifest.
    url = record.scene.file_id
      ? 'https://girder.math.unistra.fr/api/v1/file/' + record.scene.file_id + '/download'
      : 'fluid-turek-' + key + '.fields.zip'
  }
  const response = await fetch(url)
  if (!response.ok) throw new Error('Missing field archive')
  const payload = await response.arrayBuffer()
  if (remote) {
    const digest = new Uint8Array(await crypto.subtle.digest('SHA-256', payload))
    const hex = Array.from(digest, x => x.toString(16).padStart(2, '0')).join('')
    if (hex !== record.scene.sha256 || payload.byteLength !== record.scene.size) {
      throw new Error('Unexpected field archive')
    }
  }
  const data = unzipSync(new Uint8Array(payload))
  const meta = JSON.parse(strFromU8(data['meta.json']))
  if (remote && (meta.states !== record.states || meta.cells !== record.cells)) {
    throw new Error('Unexpected mesh or sample count')
  }
  return { data, meta, url }
}

export async function start() {
  const name = new URLSearchParams(location.search).get('case') || 'cfd3'
  const [title, series] = datasets[name]
  document.title = $('case').textContent = title
  // The inlet ramp is bundled with the page and works without the remote wake archives.
  let records = {}
  if (name === 'cfd3') {
    try {
      const manifest = await fetch('datasets.json')
      if (manifest.ok) records = await manifest.json()
    } catch {
      // The local fields remain available if the manifest cannot be read.
    }
  }
  for (const [label, key] of series) {
    const option = new Option(label, key)
    if (name === 'cfd3' && key !== 'cfd3-start' && !records?.['turek-' + key]?.scene) {
      option.disabled = true
      option.text += ' (unavailable)'
    }
    $('series').add(option)
  }
  const selected = location.hash.slice(1)
  if (Array.from($('series').options).some(o => !o.disabled && o.value === selected)) {
    $('series').value = selected
  }
  let data, samples, limits, n, last, points, cells
  const view = $('view')
  if (!document.createElement('canvas').getContext('webgl2')) throw new Error('WebGL unavailable')
  const window3d = vtkGenericRenderWindow.newInstance({
    background: [0.95, 0.97, 0.98], listenWindowResize: false,
  })
  window3d.setContainer(view)
  const renderer = window3d.getRenderer()
  const camera = renderer.getActiveCamera()
  const render = () => window3d.getRenderWindow().render()
  const surface = vtkPolyData.newInstance()
  const values = vtkDataArray.newInstance({ name: 'Field', values: new Float32Array(0) })
  surface.getPointData().addArray(values)
  const curlValues = vtkDataArray.newInstance({ name: 'Curl', values: new Float32Array(0) })
  surface.getCellData().addArray(curlValues)
  const mapper = vtkMapper.newInstance()
  mapper.setInputData(surface)
  mapper.setUseLookupTableScalarRange(true)
  mapper.setColorModeToMapScalars()
  mapper.setScalarModeToUsePointFieldData()
  mapper.setColorByArrayName('Field')
  const actor = vtkActor.newInstance()
  actor.setMapper(mapper)
  actor.getProperty().setLighting(false)
  actor.getProperty().setEdgeColor(0.08, 0.16, 0.26)
  renderer.addActor(actor)
  function orient() {
    const half = $('extent').getAttribute('aria-pressed') === 'true' ? 1.25 : 0.62
    camera.setParallelProjection(true)
    camera.setFocalPoint(half, 0.205, 0)
    camera.setPosition(half, 0.205, 3)
    camera.setViewUp(0, 1, 0)
    camera.setParallelScale(Math.max(0.217, (half + 0.015) * view.clientHeight / view.clientWidth))
    camera.setClippingRange(0.1, 10)
    render()
  }
  $('extent').onclick = () => {
    $('extent').setAttribute('aria-pressed', $('extent').getAttribute('aria-pressed') !== 'true')
    orient()
  }
  $('reset').onclick = () => {
    $('extent').setAttribute('aria-pressed', false)
    orient()
  }
  $('mesh').onchange = () => {
    actor.getProperty().setEdgeVisibility($('mesh').checked)
    render()
  }
  let table
  function scale() {
    const field = $('field').value
    const signed = field === 'Vorticity'
    const limit = { cfd1: 6, cfd2: 30, cfd3: 60 }[name]
    const bound = $('series').value === 'cfd3-start' ? 0.5 : limit
    const [min, max] = signed ? [-bound, bound] : limits[field]
    const next = vtkColorTransferFunction.newInstance()
    // Distinguish reversed flow even when its speed is small.
    const reverse = field === 'Horizontal velocity' && min < 0 && max > 0
    const colors = signed
      ? ['#053061', '#4393c3', '#f7f7f7', '#d6604d', '#67001f']
      : reverse ? ['#be4d18', '#fffceb', '#86cebf', '#158397', '#15345e'] : palette
    const stops = colors.map((hex, i) => {
      const rgb = hex.slice(1).match(/../g).map(s => parseInt(s, 16) / 255)
      const value = reverse ? (i === 0 ? min : max * (i - 1) / 3) : min + (max - min) * i / (colors.length - 1)
      next.addRGBPoint(value, ...rgb)
      return hex + ' ' + ((value - min) * 100 / (max - min)) + '%'
    })
    $('gradient').style.background = 'linear-gradient(90deg, ' + stops.join(',') + ')'
    mapper.setLookupTable(next)
    if (table) table.delete()
    table = next
    if (signed) mapper.setScalarModeToUseCellFieldData()
    else mapper.setScalarModeToUsePointFieldData()
    mapper.setColorByArrayName(signed ? 'Curl' : 'Field')
    $('units').textContent = field + (signed ? ' (1/s)' : field === 'Pressure' ? ' (Pa)' : ' (m/s)')
    $('min').textContent = (signed ? '≤ ' : '') + number(min)
    $('max').textContent = (signed ? '≥ ' : '') + number(max)
  }
  function reading(id, x, unit) {
    const span = document.createElement('span')
    span.textContent = unit
    $(id).replaceChildren(number(x) + ' ', span)
  }
  function draw(i) {
    const [t, drag, lift, dp] = samples[i]
    const field = $('field').value
    const frame = typed(data[i], Float32Array)
    if (field === 'Vorticity') {
      curlValues.setData(curl(points, cells, frame), 1)
    } else {
      const scalar = field === 'Pressure' ? frame.subarray(2*n) : frame.subarray(0, n)
      values.setData(field === 'Speed' ? scalar.map((u, j) => Math.hypot(u, frame[n+j])) : scalar, 1)
    }
    surface.modified()
    $('step').value = i
    $('time').textContent = t.toFixed($('series').value === 'cfd3-dt005' ? 3 : 2) + ' s'
    $('step').setAttribute('aria-valuetext', $('time').textContent)
    $('state').textContent = last ? 'Frame ' + (i + 1) + ' of ' + samples.length : 'Steady'
    view.setAttribute('aria-label', title + ', ' + field + (last ? ' at ' + $('time').textContent : ''))
    reading('drag', drag, 'N/m')
    reading('lift', lift, 'N/m')
    reading('dp', dp, 'Pa')
    render()
  }
  let timer
  function pause() {
    clearInterval(timer)
    timer = undefined
    $('play').textContent = 'Play'
  }
  $('step').oninput = () => { pause(); draw(Number($('step').value)) }
  $('field').onchange = () => { scale(); draw(Number($('step').value)) }
  $('play').onclick = () => {
    if (timer !== undefined) return pause()
    if (Number($('step').value) === last) draw(0)
    $('play').textContent = 'Pause'
    timer = setInterval(() => {
      draw(Number($('step').value) + 1)
      if (Number($('step').value) === last) pause()
    }, $('series').value === 'cfd3-dt005' ? 65 : last > 10 ? 130 : 350)
  }
  document.addEventListener('visibilitychange', () => { if (document.hidden) pause() })
  async function load() {
    pause()
    const previous = samples?.[Number($('step').value)]?.[0]
    $('series').disabled = true
    $('display').hidden = true
    $('status').hidden = false
    $('status').textContent = 'Loading the saved fields…'
    try {
      const key = $('series').value
      const { data: fields, meta, url } = await fieldArchive(key, records)
      data = fields
      samples = meta.samples
      limits = key === 'cfd3-start' ? meta.limits : ranges[name]
      last = samples.length - 1
      n = meta.nodes
      points = typed(data.points, Float32Array)
      cells = typed(data.triangles, Uint32Array)
      surface.getPoints().setData(points, 3)
      surface.getPolys().setData(cells)
      actor.getProperty().setEdgeVisibility($('mesh').checked)
      $('resolution').textContent = meta.cells.toLocaleString('en-US') + ' triangles'
      $('download').href = url
      $('timeline').hidden = last === 0
      $('step').max = last
      $('display').hidden = false
      $('status').hidden = true
      window3d.resize()
      scale()
      const match = samples.findIndex(row => Math.abs(row[0] - previous) < 1e-8)
      draw(match === -1 ? last : match)
      orient()
      history.replaceState(null, '', '#' + key)
    } catch (error) {
      $('display').hidden = true
      $('status').hidden = false
      $('status').textContent = 'The interactive fields could not load. Select another run or use the figures and CSV on the study page.'
    } finally {
      $('series').disabled = false
    }
  }
  $('series').onchange = load
  await load()
  new ResizeObserver(() => {
    if (view.clientWidth && samples) { window3d.resize(); orient() }
  }).observe(view)
  document.addEventListener('keydown', e => { if (e.key === 'Escape') pause() })
}
