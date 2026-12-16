// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only
import {
  vtkActor,
  vtkMapper,
  vtkColorTransferFunction,
  vtkGenericRenderWindow,
  vtkDataArray,
  vtkPolyData,
} from '../populations/vtk-modules.js'

const colors = {
  c: [
    '#112960',
    '#2967aa',
    '#6caacb',
    '#e2f1e8',
    '#ffe193',
    '#ed844e',
    '#ad243b',
    '#630e36',
  ],
  mu: [
    '#442268',
    '#436cb2',
    '#7ec5cf',
    '#f1f3eb',
    '#f6c575',
    '#d65e36',
    '#9f1831',
  ],
}
const label = (x) => String(Number(x.toPrecision(3)))

export function fieldView(name) {
  const node = document.getElementById(name)
  const win = vtkGenericRenderWindow.newInstance({
    background: [0.965, 0.98, 1],
    listenWindowResize: false,
  })
  win.setContainer(node)
  const renderer = win.getRenderer()
  const actor = vtkActor.newInstance()
  const mapper = vtkMapper.newInstance()
  actor.setMapper(mapper)
  actor.getProperty().setLighting(false)
  actor.getProperty().setEdgeColor(0.1, 0.18, 0.26)
  renderer.addActor(actor)
  const cam = renderer.getActiveCamera()
  cam.setParallelProjection(true)
  cam.setClippingRange(0.1, 4)
  mapper.setUseLookupTableScalarRange(true)
  mapper.setColorModeToMapScalars()
  mapper.setScalarModeToUsePointFieldData()
  mapper.setColorByArrayName(name)
  mapper.setInterpolateScalarsBeforeMapping(true)
  const palette = colors[name]
  document.getElementById(name + '-scale').style.background =
    'linear-gradient(90deg,' + palette.join(',') + ')'
  const lut = vtkColorTransferFunction.newInstance()
  mapper.setLookupTable(lut)
  let data, range
  return {
    camera(volume, height, angle) {
      const radians = (angle * Math.PI) / 180
      const center = volume ? height / 2 : height
      cam.setFocalPoint(0.5, 0.5, center)
      if (volume) {
        cam.setPosition(
          0.5 + 2 * Math.cos(radians),
          0.5 + 2 * Math.sin(radians),
          center + 1.48
        )
        cam.setViewUp(0, 0, 1)
      } else {
        cam.setPosition(0.5, 0.5, center + 2)
        cam.setViewUp(0, 1, 0)
      }
      cam.setParallelScale(volume ? 0.87 : 0.5)
      actor.getProperty().setLighting(volume)
      actor.getProperty().setAmbient(0.62)
      actor.getProperty().setDiffuse(0.38)
    },
    init(xyz, triangles) {
      const mesh = vtkPolyData.newInstance()
      mesh.getPoints().setData(xyz, 3)
      const polys = new Uint32Array((4 * triangles.length) / 3)
      for (let i = 0; i < triangles.length / 3; i++) {
        polys[4 * i] = 3
        polys.set(triangles.subarray(3 * i, 3 * i + 3), 4 * i + 1)
      }
      mesh.getPolys().setData(polys)
      data = vtkDataArray.newInstance({
        name,
        values: new Float32Array(xyz.length / 3),
      })
      mesh.getPointData().addArray(data)
      mapper.setInputData(mesh)
      win.resize()
    },
    paint(values, bounds, limits, edges) {
      const [lo, hi] = limits
      if (!range || range[0] !== lo || range[1] !== hi) {
        range = limits
        lut.removeAllPoints()
        palette.forEach((color, i) =>
          lut.addRGBPoint(
            lo + ((hi - lo) * i) / (palette.length - 1),
            ...color
              .slice(1)
              .match(/../g)
              .map((s) => parseInt(s, 16) / 255)
          )
        )
        document.getElementById(name + '-labels').replaceChildren(
          ...[lo, (lo + hi) / 2, hi].map((x) => {
            const el = document.createElement('span')
            el.textContent = label(x)
            return el
          })
        )
      }
      data.getData().set(values)
      data.modified()
      mapper.getInputData().modified()
      actor.getProperty().setEdgeVisibility(edges)
      document.getElementById(name + '-range').textContent =
        'Range ' + bounds.map(label).join(' to ')
      win.getRenderWindow().render()
    },
    resize: () => win.resize(),
  }
}

export function energyPlot(canvas, history, idx) {
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    r = window.devicePixelRatio || 1
  canvas.width = w * r
  canvas.height = h * r
  const p = canvas.getContext('2d')
  p.scale(r, r)
  p.font = '12px system-ui'
  const yMax = Math.max(...history.map((row) => row[4])) * 1.04
  const end = history.at(-1)[0]
  const x = (t) => 42 + ((w - 80) * t) / end
  const y = (e) => h - 32 - ((h - 48) * e) / yMax
  p.textAlign = 'right'
  p.fillStyle = '#44576b'
  for (let i = 0; i <= 3; i++) {
    const value = (yMax * i) / 3
    p.fillText(label(value), 34, y(value) + 4)
    p.fillStyle = '#dbe4eb'
    p.fillRect(42, y(value), w - 80, 1)
    p.fillStyle = '#44576b'
  }
  p.textAlign = 'center'
  const n = w > 490 ? 4 : 2
  for (let i = 0; i <= n; i++)
    p.fillText(label((end * i) / n), x((end * i) / n), h - 10)
  p.lineWidth = 2.3
  const styles = getComputedStyle(canvas)
  for (const [col, variable] of [
    [4, '--total'],
    [2, '--bulk'],
    [3, '--gradient'],
  ]) {
    p.strokeStyle = styles.getPropertyValue(variable)
    p.setLineDash(col === 2 ? [5, 5] : [])
    p.beginPath()
    for (const row of history) p.lineTo(x(row[0]), y(row[col]))
    p.stroke()
  }
  const row = history[idx]
  p.fillStyle = '#122f49'
  p.fillRect(x(row[0]) - 0.5, 8, 1, h - 38)
  p.beginPath()
  p.arc(x(row[0]), y(row[4]), 4.5, 0, Math.PI * 2)
  p.fill()
  p.strokeStyle = 'white'
  p.lineWidth = 1.5
  p.stroke()
  canvas.onclick = (e) => {
    const time = ((e.offsetX - 42) * end) / (w - 80)
    const nearest = history.reduce(
      (best, row, i) =>
        Math.abs(row[0] - time) < Math.abs(history[best][0] - time) ? i : best,
      0
    )
    const slider = document.getElementById('time')
    slider.value = nearest
    slider.dispatchEvent(new Event('input'))
  }
}
