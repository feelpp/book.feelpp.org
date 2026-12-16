// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only

const fmt = (n) =>
  Math.abs(n) < 1e-12 ? '0' : String(Number(n.toPrecision(4)))

/** Show a matched pair on one set of axes, including any negative excursions. */
export function drawChart(canvas, series, index, col, seek) {
  const w = canvas.clientWidth,
    h = canvas.clientHeight,
    r = devicePixelRatio || 1
  canvas.width = w * r
  canvas.height = h * r
  const p = canvas.getContext('2d')
  p.scale(r, r)
  p.font = '12px system-ui'
  const margin = 66,
    width = w - margin - 22
  const times = series[0].map((row) => row[0])
  const end = times.at(-1)
  const values = series.flatMap((a) => a.map((row) => row[col]))
  const low = Math.min(...values)
  const high = Math.max(...values)
  const dy = Math.max(high - low, 1e-9)
  const x = (t) => margin + (width * t) / end
  const y = (v) => h - 32 - ((h - 48) * (v - low)) / dy
  p.textAlign = 'right'
  for (let i = 0; i < 4; i++) {
    const v = low + (i * dy) / 3
    p.fillStyle = '#44576b'
    p.fillText(fmt(v), margin - 8, y(v) + 4)
    p.fillStyle = '#dbe4eb'
    p.fillRect(margin, y(v), width, 1)
  }
  p.textAlign = 'center'
  const count = w > 490 ? 5 : 2
  p.fillStyle = '#44576b'
  for (let i = 0; i <= count; i++)
    p.fillText(fmt((end * i) / count), x((end * i) / count), h - 10)
  p.fillRect(x(times[index]) - 0.5, 8, 1, h - 38)
  const styles = getComputedStyle(canvas)
  series.forEach((rows, i) => {
    const color = styles.getPropertyValue(i ? '--bulk' : '--total')
    p.strokeStyle = color
    p.lineWidth = 2.2
    p.setLineDash(i ? [6, 4] : [])
    p.beginPath()
    for (const row of rows) p.lineTo(x(row[0]), y(row[col]))
    p.stroke()
    p.setLineDash([])
    p.fillStyle = color
    p.beginPath()
    p.arc(x(times[index]), y(rows[index][col]), 4.5, 0, Math.PI * 2)
    p.fill()
    p.strokeStyle = '#fff'
    p.lineWidth = 1.5
    p.stroke()
    document.getElementById(i ? 'readingB' : 'readingA').textContent =
      (i ? 'B' : 'A') + ' = ' + fmt(rows[index][col])
  })
  canvas.onclick = (e) =>
    seek(Math.round(((e.offsetX - margin) / width) * (times.length - 1)))
}
