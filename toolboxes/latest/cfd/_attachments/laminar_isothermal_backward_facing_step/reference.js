// SPDX-License-Identifier: GPL-3.0-only
// Pair only the original solver probes and the transcribed measurements at
// identical coordinates. VTK vertex interpolation would lose the P2 edges.
const $ = (id) => document.getElementById(id)
const navy = '#102e4c'
const green = '#00786a'

function chart(pairs, axes, marker) {
  const svg = $('plot')
  svg.setAttribute(
    'aria-label',
    $('comparison-title').textContent +
      '. Circles show Armaly et al. Squares show Feel++ at the same coordinates.',
  )
  svg.replaceChildren()
  function draw(name, attrs, value = '') {
    const node = document.createElementNS(svg.namespaceURI, name)
    for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v)
    node.textContent = value
    svg.append(node)
  }
  const { xmin, xmax, xticks, yticks, xlabel, ylabel } = axes
  const x = (t) => 48 + (298 * (t - xmin)) / (xmax - xmin)
  const y = (t) => 193 - (171 * t) / axes.ymax
  const guide = '#cedde6'
  const center = { 'text-anchor': 'middle' }
  if (marker.y != null) {
    draw('rect', { x: 48, y: y(marker.y) - 5, width: 298, height: 10, fill: '#ffe4b2' })
  } else {
    draw('rect', { x: x(marker.x) - 5, y: 12, width: 10, height: 181, fill: '#ffe4b2' })
  }
  for (const a of xticks) {
    draw('path', { d: `M ${x(a)} 12 V 193`, stroke: a === 0 ? '#7590a0' : guide })
    draw('text', { x: x(a), y: 212, ...center }, a)
  }
  for (const a of yticks) {
    draw('path', { d: `M 48 ${y(a)} H 346`, stroke: guide })
    draw('text', { x: 39, y: y(a) + 4, 'text-anchor': 'end' }, a)
  }
  draw('text', { x: 197, y: 234, ...center }, xlabel)
  draw('text', { transform: 'translate(13 102) rotate(-90)', ...center }, ylabel)
  function project(p, name) {
    return marker.y != null ? [x(p[name]), y(p.y)] : [x(p.x), y(p[name])]
  }
  draw('polyline', {
    points: pairs.map((p) => project(p, 'sim').join(',')).join(' '),
    fill: 'none',
    stroke: green,
    'stroke-width': 1.5,
  })
  for (const p of pairs) {
    const [u, v] = project(p, 'sim')
    const [cx, cy] = project(p, 'ref')
    draw('rect', {
      x: u - 2.2,
      y: v - 2.2,
      width: 4.4,
      height: 4.4,
      fill: green,
      'data-series': 'solver',
    })
    draw('circle', {
      cx,
      cy,
      r: 4.2,
      stroke: navy,
      'stroke-width': 1.5,
      fill: 'none',
      'data-series': 'reference',
    })
  }
}

function showLengths(run, runs) {
  const pairs = runs
    .filter((r) => r.reference != null)
    .map((r) => ({ x: r.rs, ref: r.reference, sim: r.xr }))
    .sort((a, b) => a.x - b.x)
  $('probe').hidden = true
  $('comparison-title').textContent = 'First floor reattachment'
  $('source').textContent = 'Fig. 18(a).'
  $('value').textContent =
    `Reₛ = ${run.rs.toFixed(2)} · measured ${run.reference.toFixed(2)} S · computed ${run.xr.toFixed(3)} S.`
  $('difference').textContent =
    'The highlighted pair matches the selected Reynolds number. The open circle on the floor marks the measured location.'
  chart(
    pairs,
    {
      xmin: 16,
      xmax: 317,
      ymax: 12,
      xticks: [50, 100, 150, 200, 250, 300],
      yticks: [0, 2, 4, 6, 8, 10, 12],
      xlabel: 'Step Reynolds number, Reₛ',
      ylabel: 'Reattachment length, xᵣ/S',
    },
    { x: run.rs },
  )
}

function profileAxes(re) {
  const bounds =
    re === 389
      ? { xmin: -0.15, xmax: 0.9, xticks: [0, 0.2, 0.4, 0.6, 0.8] }
      : { xmin: -0.4, xmax: 2.4, xticks: [0, 0.5, 1, 1.5, 2] }
  return {
    ...bounds,
    ymax: 10.1,
    yticks: [0, 2, 4, 6, 8, 10],
    xlabel: 'Axial velocity (m/s)',
    ylabel: 'Height above floor (mm)',
  }
}

function showProfile(run, rows, locate) {
  const stations = [...new Set(rows.map((p) => p.x))].sort((a, b) => a - b)
  const station = $('station')
  const height = $('height')
  const previous = station.value
  $('probe').hidden = false
  $('comparison-title').textContent = 'Axial velocity at matched probes'
  $('source').textContent = '(1983), Figs. 5 and 16. The stations follow these figures.'
  station.replaceChildren()
  for (const x of stations)
    station.add(new Option(`x/S = ${x} · x = ${Number((4.9 * x).toFixed(3))} mm`, x))
  station.value =
    previous && stations.includes(Number(previous)) ? previous : run.rd === 389 ? '5.41' : '7.04'
  function changeStation(center) {
    const points = rows.filter((p) => p.x === Number(station.value)).sort((a, b) => a.y - b.y)
    const rms = Math.sqrt(
      points.reduce((sum, p) => sum + (p.sim - p.ref) ** 2, 0) / points.length,
    )
    $('difference').textContent =
      `RMS difference ${rms.toFixed(5)} m/s over ${points.length} probes. The dashed line marks this station on the flow map.`
    height.max = points.length - 1
    height.value = points.findIndex((p) => p.ref === Math.min(...points.map((q) => q.ref)))
    function render(recenter) {
      const p = points[Number(height.value)]
      height.setAttribute('aria-valuetext', p.y.toFixed(2) + ' mm')
      $('value').textContent =
        `y = ${p.y.toFixed(2)} mm · measured ${p.ref.toFixed(4)} m/s · computed ${p.sim.toFixed(4)} m/s. Difference ${(p.sim - p.ref).toFixed(4)} m/s.`
      chart(points, profileAxes(run.rd), p)
      locate(p, recenter)
    }
    height.oninput = () => render(true)
    render(center)
  }
  station.onchange = () => changeStation(true)
  changeStation(false)
}

export async function makeComparison(datasets, locate) {
  const response = await fetch('./matched.csv')
  if (!response.ok) throw Error('Solver probes unavailable.')
  // The checked CSV has one selector, one sample ID and five numeric columns.
  const data = (await response.text())
    .trim()
    .split(/\r?\n/)
    .slice(1)
    .map((line) => {
      const [key, re, , x, y, ref, sim] = line.split(',')
      if (
        datasets[key]?.rd !== Number(re) ||
        ![x, y, ref, sim].every((v) => v && Number.isFinite(Number(v)))
      )
        throw Error('Unmatched solver probe.')
      return { key, x: Number(x), y: 1000 * Number(y), ref: Number(ref), sim: Number(sim) }
    })
  return (key) => {
    const run = datasets[key]
    if (run.reference != null) {
      showLengths(run, Object.values(datasets))
      locate(null, false)
    } else {
      showProfile(
        run,
        data.filter((p) => p.key === key),
        locate,
      )
    }
  }
}
