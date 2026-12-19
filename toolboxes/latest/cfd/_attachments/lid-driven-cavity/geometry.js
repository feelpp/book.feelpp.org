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
  for (let n = 0; n < cells.length; n += 5) {
    let a = [],
      b = []
    for (let i = n + 1; i < n + 5; i++) {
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

// Draw thin ribbons tangent to the recorded in-plane velocity.
// Lift them just above the section so the two surfaces do not flicker.
export function streamlines(points, counts, z) {
  const vertices = [],
    faces = []
  let offset = 0
  for (const count of counts) {
    let length = 0
    for (let k = 1; k < count; k++) {
      const i = 3 * (offset + k)
      const x = points[i - 3],
        y = points[i - 2]
      const dx = points[i] - x,
        dy = points[i + 1] - y
      const step = Math.hypot(dx, dy)
      if (step < 1e-8) continue
      const u = dx / step,
        v = dy / step
      const j = vertices.length / 3,
        w = 0.0014
      vertices.push(
        x - v * w,
        y + u * w,
        z,
        x + v * w,
        y - u * w,
        z,
        x + dx - v * w,
        y + dy + u * w,
        z,
        x + dx + v * w,
        y + dy - u * w,
        z,
      )
      faces.push(3, j, j + 1, j + 2, 3, j + 2, j + 1, j + 3)
      length += step
      if (length > 0.17) {
        const n = vertices.length / 3
        vertices.push(
          x - v * 0.009,
          y + u * 0.009,
          z,
          x + v * 0.009,
          y - u * 0.009,
          z,
          x + u * 0.025,
          y + v * 0.025,
          z,
        )
        faces.push(3, n, n + 1, n + 2)
        length = 0
      }
    }
    offset += count
  }
  return [new Float32Array(vertices), new Uint32Array(faces)]
}
