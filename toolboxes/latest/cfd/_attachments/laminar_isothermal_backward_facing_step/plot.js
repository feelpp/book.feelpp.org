// SPDX-License-Identifier: GPL-3.0-only
// Screen-space annotations use the same isotropic scale as the VTK camera.
const $ = (id) => document.getElementById(id)
const top = 10.1 / 4.9
const scalarColors = ['#223572', '#216caa', '#26aba8', '#c5df96', '#fbcd5a', '#db5c48', '#9e1d49']
const axialColors = ['#184b9e', '#6db3eb', '#e7f7ff', '#ffcb6b', '#dd593a', '#8d1e49']

export function extent(xr, preset) {
  const centre = { eddy: (xr + 0.6) / 2, step: 1.6, floor: xr, upper: 19.04 }
  const span = { eddy: xr + 3.2, step: 5.2, floor: 4.4, upper: 6.2 }
  if (preset) $('pan').value = centre[preset]
  $('center').textContent = Number($('pan').value).toFixed(2)
  const width = $('canvas').clientWidth
  const dx = span[preset || 'floor']
  const height = Math.round((width * 2.12) / dx + 44)
  $('canvas').style.height = height + 'px'
  const scale = width / dx
  const left = Number($('pan').value) - dx / 2
  return { width, height, scale, left, right: left + dx, midY: top / 2 - 9 / scale }
}

export function paintScale(field, values, xyz, box) {
  const fixed = field === 'axial'
  const colors = fixed ? axialColors : scalarColors
  let lo = Infinity,
    hi = -Infinity
  for (let i = 0; i < values.length; i++) {
    if (xyz[3 * i] < box.left - 0.21 || xyz[3 * i] > box.right + 0.21) continue
    lo = Math.min(lo, values[i])
    hi = Math.max(hi, values[i])
  }
  if (field === 'speed') lo = 0
  const stops = colors.map((_, i) => i / (colors.length - 1))
  const levels = fixed ? [-0.25, -0.125, 0, 0.5, 1, 1.6] : stops.map((t) => lo + (hi - lo) * t)
  $('scale').style.background = 'linear-gradient(to right,' + colors.join(',') + ')'
  $('ticks').replaceChildren()
  levels.forEach((value, i) => {
    if (fixed ? i === 1 || (box.width < 400 && i === 4) : i % 2) return
    const tick = document.createElement('span')
    tick.textContent = fixed ? value : Number(value.toPrecision(3))
    tick.style.left = stops[i] * 100 + '%'
    $('ticks').append(tick)
  })
  $('units').textContent = {
    axial: 'u/U · fixed scale · blue shows reverse flow',
    speed: 'Speed (m/s) · local scale',
    pressure: 'Gauge pressure (Pa) · local scale',
  }[field]
  return colors.map((hex, i) => [
    levels[i],
    ...hex
      .slice(1)
      .match(/../g)
      .map((c) => parseInt(c, 16) / 255),
  ])
}

export function annotate(box, lines, run, probe) {
  const { xr, reference } = run
  const { width, height, left, right, scale, midY } = box
  const svg = $('traces')
  svg.setAttribute('viewBox', '0 0 ' + width + ' ' + height)
  svg.replaceChildren()
  function draw(name, attrs, value = '') {
    const node = document.createElementNS(svg.namespaceURI, name)
    for (const [key, v] of Object.entries(attrs)) node.setAttribute(key, v)
    node.textContent = value
    svg.append(node)
  }
  const x = (t) => (t - left) * scale
  const y = (t) => height / 2 + (midY - t) * scale
  const navy = '#102e4c'
  const floor = y(0)
  if ($('lines').checked) {
    for (const line of lines) {
      // A repeated arrow shows direction even when a zoom clips the start.
      const points = line.filter(([s]) => s >= left - 0.05 && s <= right + 0.05)
      if (points.length < 2) continue
      const stride = Math.max(1, Math.floor(0.7 / (scale * 0.025)))
      const path = line
        .filter((_, i) => !(i % stride))
        .map(([s, t]) => x(s).toFixed(1) + ',' + y(t).toFixed(1))
      draw('polyline', {
        points: path.join(' '),
        fill: 'none',
        stroke: navy,
        'stroke-width': 1.05,
        opacity: 0.87,
      })
      const start =
        line[0][0] < 0 ? Math.round((line[0][1] - 0.94) * 84) : Math.floor(line.length / 10)
      for (let i = start; i < line.length - 1; i += 140) {
        const [u, v] = line[i],
          [u2, v2] = line[i + 1]
        if (u < left || u > right) continue
        const angle = (Math.atan2(v - v2, u2 - u) * 180) / Math.PI
        draw('path', {
          d: 'M -4 -2.7 L 4 0 L -4 2.7 Z',
          fill: navy,
          transform: 'translate(' + x(u) + ' ' + y(v) + ') rotate(' + angle + ')',
        })
      }
    }
  }
  draw('path', {
    d:
      'M 0 ' +
      y(1) +
      ' H ' +
      x(0) +
      ' V ' +
      floor +
      ' H ' +
      width +
      ' M 0 ' +
      y(top) +
      ' H ' +
      width,
    fill: 'none',
    stroke: navy,
    'stroke-width': 1.5,
  })
  const step = scale > 65 ? 1 : scale > 29 ? 2 : 4
  for (let t = Math.ceil(left / step) * step; t < right; t += step) {
    if (x(t) < 10 || x(t) > width - 40) continue
    draw('path', { d: 'M ' + x(t) + ' ' + (floor + 1) + ' v 5', stroke: navy })
    draw('text', { x: x(t), y: height - 9, 'text-anchor': 'middle' }, t)
  }
  draw('text', { x: width - 9, y: height - 9, 'text-anchor': 'end' }, 'x/S')
  if (probe && probe.x >= left && probe.x <= right) {
    const cx = x(probe.x)
    const cy = y(probe.y / 4.9)
    draw('path', {
      d: 'M ' + cx + ' ' + y(top) + ' V ' + y(probe.x === 0 ? 1 : 0),
      stroke: navy,
      'stroke-width': 1.8,
      'stroke-dasharray': '5 3',
    })
    draw('circle', {
      id: 'probe-marker',
      cx,
      cy,
      r: 4.7,
      fill: '#ffe4b2',
      stroke: navy,
      'stroke-width': 1.7,
    })
  }
  if (reference != null && reference >= left && reference <= right) {
    draw('circle', {
      cx: x(reference),
      cy: floor,
      r: 7.6,
      stroke: 'white',
      'stroke-width': 4,
      fill: 'none',
    })
    draw('circle', {
      id: 'reference-marker',
      cx: x(reference),
      cy: floor,
      r: 7.6,
      stroke: navy,
      'stroke-width': 2,
      fill: 'none',
    })
  }
  if (xr >= left && xr <= right) {
    draw('circle', {
      cx: x(xr),
      cy: floor,
      r: 4.7,
      fill: '#a11c46',
      stroke: 'white',
      'stroke-width': 1.7,
    })
  }
}
