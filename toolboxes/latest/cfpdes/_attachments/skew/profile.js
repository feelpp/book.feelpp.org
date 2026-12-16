// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only

const number = (x) => String(Number(x.toPrecision(4)))

/** Interpolate between successive triangle-edge intersections at x = 1/2. */
export function sample(rows, y) {
  const end = rows.findIndex(([p]) => p >= y)
  if (end === 0) return rows[0][1]
  const [a, u] = rows[end - 1]
  const [b, v] = rows[end]
  return u + ((y - a) * (v - u)) / (b - a)
}

/** The graph always shows the full range of the two sections, including excursions. */
export function plot(canvas, curves, y) {
  const w = canvas.clientWidth,
    h = canvas.clientHeight
  const ratio = window.devicePixelRatio || 1
  canvas.width = Math.round(ratio * w)
  canvas.height = Math.round(ratio * h)
  const ctx = canvas.getContext('2d')
  ctx.scale(ratio, ratio)
  const values = curves.flatMap((rows) => rows.map(([, u]) => u))
  const hi = Math.max(1, ...values),
    lo = Math.min(0, ...values)
  const x = (t) => 67 + t * (w - 88)
  const v = (s) => 20 + (h - 55) * ((hi - s) / (hi - lo))
  function trace(points, color, width, dash = []) {
    ctx.beginPath()
    ctx.strokeStyle = color
    ctx.lineWidth = width
    ctx.setLineDash(dash)
    for (const [a, b] of points) ctx.lineTo(x(a), v(b))
    ctx.stroke()
  }
  ctx.fillStyle = '#e9f4f1'
  ctx.fillRect(x(0), v(1), x(1) - x(0), v(0) - v(1))
  ctx.font = '12px system-ui'
  ctx.fillStyle = '#344d63'
  ctx.textAlign = 'right'
  for (let i = 0; i <= 4; i++) {
    const level = lo + ((hi - lo) * i) / 4
    trace(
      [
        [0, level],
        [1, level],
      ],
      '#d5e0e6',
      1
    )
    ctx.fillText(number(level), x(0) - 5, v(level) + 4)
  }
  ctx.fillText('u', 16, 11)
  ctx.textAlign = 'center'
  for (const t of [0, 0.25, 0.5, 0.75, 1]) ctx.fillText(String(t), x(t), h - 16)
  ctx.fillText('y', x(1) + 11, h - 16)
  trace(
    [
      [0.7, lo],
      [0.7, hi],
    ],
    '#596c80',
    1.8,
    [2, 3]
  )
  trace(
    [
      [y, lo],
      [y, hi],
    ],
    '#45596a',
    1
  )
  const style = getComputedStyle(document.querySelector('main'))
  curves.forEach((rows, i) => {
    const color = style.getPropertyValue(i ? '--second' : '--first').trim()
    trace(rows, color, 2.2, i ? [6, 3] : [])
    ctx.fillStyle = color
    ctx.beginPath()
    ctx.arc(x(y), v(sample(rows, y)), i ? 3.5 : 5, 0, 2 * Math.PI)
    ctx.fill()
  })
}
