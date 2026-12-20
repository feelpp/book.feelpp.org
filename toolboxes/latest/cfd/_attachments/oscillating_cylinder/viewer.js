// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only
const $ = id => document.getElementById(id)
const mm = value => Math.round(value * 1e6) / 1000
const traceX = row => $('plot').viewBox.baseVal.width * row.time_s / 0.1

async function load(path) {
  const response = await fetch(path)
  if (!response.ok) throw new Error(path)
  return response
}

async function data() {
  const [geometry, measurements] = await Promise.all([load('wall-meshes.json'), load('wall-quality.csv')])
  const meshes = await geometry.json()
  // check-wall.py emits a numeric CSV with a single header row.
  const [header, ...lines] = (await measurements.text()).trim().split(/\r?\n/)
  const names = header.split(',')
  const rows = lines.map(line => {
    const values = line.split(',').map(Number)
    if (values.length !== names.length || !values.every(Number.isFinite)) throw new Error('Invalid row')
    return Object.fromEntries(names.map((name, i) => [name, values[i]]))
  })
  for (const mesh of meshes) {
    mesh.steps = rows.filter(r => r.sectors === mesh.sectors && r.layers === mesh.layers)
    if (mesh.steps.length !== 81 || mesh.steps.some((r, i) =>
      r.triangles * 4 !== mesh.polys.length || Math.abs(r.time_s - i * 0.00125) > 1e-10
    )) throw new Error('Time or mesh mismatch')
  }
  return meshes
}

async function scene(fallback) {
  if (!document.createElement('canvas').getContext('webgl2')) throw new Error('WebGL unavailable')
  const { vtkPolyData, vtkActor, vtkMapper, vtkGenericRenderWindow } =
    await import('../../../cfpdes/_attachments/populations/vtk-modules.js')
  const view = $('view')
  view.hidden = false
  const win = vtkGenericRenderWindow.newInstance({
    background: [242 / 255, 247 / 255, 250 / 255], listenWindowResize: false,
  })
  win.setContainer(view)
  const canvas = view.querySelector('canvas')
  if (!canvas.getContext('webgl2')) throw new Error('WebGL unavailable')
  const renderer = win.getRenderer()
  const camera = renderer.getActiveCamera()
  const render = () => win.getRenderWindow().render()

  function addActor(poly) {
    const mapper = vtkMapper.newInstance()
    mapper.setInputData(poly)
    const actor = vtkActor.newInstance()
    actor.setMapper(mapper)
    renderer.addActor(actor)
    return actor
  }
  const surface = vtkPolyData.newInstance()
  const wall = addActor(surface)
  const style = wall.getProperty()
  style.setColor(0.13, 0.76, 0.72)
  style.setAmbient(0.38)
  style.setDiffuse(0.62)
  style.setEdgeVisibility(true)
  style.setEdgeColor(0.07, 0.22, 0.31)

  // Thin outlines at the centre and the two extremes give a fixed spatial scale.
  const outline = vtkPolyData.newInstance()
  const guides = [-0.2, 0, 0.2].map(shift => {
    const actor = addActor(outline)
    actor.setPosition(0, shift, 0)
    actor.getProperty().setColor(0.48, 0.6, 0.68)
    actor.getProperty().setLighting(false)
    return { actor, shift }
  })
  let active
  function draw(mesh, shift) {
    if (mesh !== active) {
      active = mesh
      const { points, polys, sectors, layers } = mesh
      surface.getPoints().setData(Float32Array.from(points), 3)
      surface.getPolys().setData(Uint32Array.from(polys))
      const lines = []
      for (const start of [0, sectors * layers]) {
        lines.push(sectors + 1)
        for (let i = 0; i <= sectors; ++i) lines.push(start + i % sectors)
      }
      for (let i = 0; i < sectors; i += sectors / 4) lines.push(2, i, i + sectors * layers)
      outline.setPoints(surface.getPoints())
      outline.getLines().setData(Uint32Array.from(lines))
    }
    wall.setPosition(0, shift, 0)
    for (const g of guides) g.actor.setVisibility(Math.abs(shift - g.shift) > 1e-8)
    renderer.resetCameraClippingRange()
    render()
  }
  function reset() {
    win.resize()
    camera.setParallelProjection(true)
    camera.setFocalPoint(0, 0, 0.1)
    camera.setPosition(1, 0, 0.55)
    camera.setViewUp(0, 0, 1)
    camera.setParallelScale(Math.max(0.16, 0.34 * view.clientHeight / view.clientWidth))
    renderer.resetCameraClippingRange()
    render()
  }
  const resize = new ResizeObserver(() => { if (!view.hidden) reset() })
  resize.observe(view)
  canvas.addEventListener('webglcontextlost', () => {
    resize.disconnect()
    fallback()
  }, { once: true })
  return { draw, reset }
}

async function start() {
  const meshes = await data()
  const slider = $('step')
  for (const m of meshes) $('series').add(new Option(`${m.sectors} × ${m.layers}`))
  $('series').selectedIndex = 1
  $('series').disabled = false
  slider.max = meshes[0].steps.length - 1
  slider.value = 10
  $('status').hidden = true
  $('display').hidden = false
  let vtk, mesh, timer

  function show() {
    const row = mesh.steps[slider.valueAsNumber]
    const shift = mm(row.delta_y_m)
    $('time').textContent = (row.time_s * 1000).toFixed(2) + ' ms'
    slider.setAttribute('aria-valuetext', $('time').textContent)
    $('shift').textContent = shift.toFixed(1) + ' mm'
    $('angle').textContent = row.min_angle_deg.toFixed(3) + '°'
    $('gap').textContent = mm(row.max_chord_gap_m).toFixed(3) + ' mm'
    $('cursor').setAttribute('d', `M${traceX(row)} -240V240`)
    $('ring').setAttribute('transform', `translate(${shift} 0)`)
    $('nodes').setAttribute('transform', `translate(${shift} 0)`)
    if (vtk && !$('view').hidden) vtk.draw(mesh, row.delta_y_m)
  }
  function select() {
    mesh = meshes[$('series').selectedIndex]
    const ring = Array.from({ length: mesh.sectors }, (_, i) =>
      [mm(mesh.points[3 * i + 1]), mm(mesh.points[3 * i])].join(','))
    $('ring').setAttribute('points', ring.join(' '))
    $('nodes').setAttribute('d', ring.map(p => 'M' + p + 'h0').join(''))
    $('count').textContent = mesh.steps[0].triangles.toLocaleString('en-US') + ' triangles'
    $('trace').setAttribute('points', mesh.steps.map(r => [traceX(r), -mm(r.delta_y_m)]).join(' '))
    show()
  }
  function pause() {
    clearInterval(timer)
    timer = null
    $('play').textContent = 'Play'
  }
  $('play').onclick = () => {
    if (timer) return pause()
    if (slider.value === slider.max) slider.value = 0
    $('play').textContent = 'Pause'
    show()
    timer = setInterval(() => {
      slider.stepUp()
      show()
      if (slider.value === slider.max) pause()
    }, 100)
  }
  slider.oninput = () => { pause(); show() }
  $('plot').onclick = event => {
    pause()
    const box = $('plot').getBoundingClientRect()
    slider.value = Math.round((event.clientX - box.left) * slider.max / box.width)
    show()
  }
  $('series').onchange = () => { pause(); select() }
  document.addEventListener('visibilitychange', () => { if (document.hidden) pause() })
  select()

  function switchView(use3d) {
    $('view').hidden = !use3d
    $('plan').toggleAttribute('hidden', use3d)
    $('toggle').hidden = !vtk
    $('toggle').textContent = use3d ? 'Top view' : '3D view'
    $('reset').hidden = !use3d
    $('mode').textContent = use3d ? 'Drag to rotate · Scroll to zoom' : 'Top view · Wall vertices'
    show()
    if (use3d) vtk.reset()
  }
  function fallback() {
    vtk = null
    switchView(false)
    $('mode').textContent = 'Top view · 3D unavailable'
    $('mode').style.display = 'inline'
  }
  $('reset').onclick = () => vtk.reset()
  $('toggle').onclick = () => switchView($('view').hidden)
  try {
    vtk = await scene(fallback)
    switchView(true)
  } catch {
    fallback()
  }
}

start().catch(() => {
  $('display').hidden = true
  $('status').hidden = false
  $('status').textContent = 'Could not load the wall data. See the plots and table on the study page.'
})
