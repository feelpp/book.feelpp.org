// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only

// Intersect each tetrahedron with a level of the P1 interpolant of nodal speed.
// A 2+2 split gives a quadrilateral. Share edge crossings between neighbours.
export function isosurface(xyz, cells, speed, level) {
  const vertices = [],
    faces = [],
    cache = new Map()
  function crossing(i, j) {
    const key = Math.min(i, j) * speed.length + Math.max(i, j)
    if (cache.has(key)) return cache.get(key)
    const s = (level - speed[i]) / (speed[j] - speed[i])
    const index = vertices.length / 3
    for (let k = 0; k < 3; k++) vertices.push((1 - s) * xyz[3 * i + k] + s * xyz[3 * j + k])
    cache.set(key, index)
    return index
  }
  for (let n = 0; n < cells.length; n += 4) {
    let a = [],
      b = []
    for (let i = n; i < n + 4; i++) {
      const v = cells[i]
      if (speed[v] >= level) a.push(v)
      else b.push(v)
    }
    if (!a.length || !b.length) continue
    if (a.length === 3) [a, b] = [b, a]
    const x = crossing(a[0], b[0]),
      y = crossing(a[0], b[1])
    if (a.length === 1) faces.push(3, x, y, crossing(a[0], b[2]))
    else {
      const u = crossing(a[1], b[0]),
        v = crossing(a[1], b[1])
      faces.push(3, x, y, u, 3, y, v, u)
    }
  }
  return [new Float32Array(vertices), new Uint32Array(faces)]
}
function unit([x, y, z]) {
  const l = Math.hypot(x, y, z)
  return [x / l, y / l, z / l]
}
function cross([x, y, z], [a, b, c]) {
  return [y * c - z * b, z * a - x * c, x * b - y * a]
}

// Sweep thin tubes along recorded lines. The arrow cones point downstream.
export function tubes(points, lengths) {
  const xyz = [],
    polys = [],
    sides = 5
  const p = (i) => points.subarray(3 * i, 3 * i + 3)
  let start = 0
  for (const length of lengths) {
    let normal
    for (let i = 0; i < length; i++) {
      const node = start + i
      const first = p(i === 0 ? node : node - 1),
        last = p(i === length - 1 ? node : node + 1)
      const direction = unit(Array.from(last, (v, j) => v - first[j]))
      if (!normal || Math.abs(direction.reduce((s, v, j) => s + v * normal[j], 0)) > 0.98)
        normal = Math.abs(direction[2]) < 0.9 ? [0, 0, 1] : [1, 0, 0]
      const side = unit(cross(normal, direction))
      normal = cross(direction, side)
      const offset = xyz.length / 3,
        center = p(node)
      const arrow = i % 25 === 9 && i + 2 < length
      for (let j = 0; j < sides; j++) {
        const angle = (j * 2 * Math.PI) / sides
        const radius = arrow ? 0.19 : 0.041
        for (let k = 0; k < 3; k++)
          xyz.push(center[k] + radius * (normal[k] * Math.cos(angle) + side[k] * Math.sin(angle)))
        if (i === 0) continue
        const a = offset + j,
          b = offset + ((j + 1) % sides)
        polys.push(3, a - sides, b - sides, b, 3, b, a, a - sides)
      }
    }
    start += length
  }
  return [new Float32Array(xyz), new Uint32Array(polys)]
}
