// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only
// In the extruded mesh, every horizontal layer is made of tetrahedron faces.
// Use those faces without sampling onto an unrelated image grid.
export function layers(xyz, cells) {
  const z = (i) => xyz[i * 3 + 2]
  const planes = new Map()
  const sides = []
  const faces = [
    [1, 2, 3],
    [0, 3, 2],
    [0, 1, 3],
    [0, 2, 1],
  ]
  for (let i = 0; i < cells.length; i += 4) {
    for (const [other, face] of faces.entries()) {
      const a = cells[i + face[0]],
        b = cells[i + face[1]],
        c = cells[i + face[2]]
      if (z(a) === z(b) && z(b) === z(c)) {
        // For each interior face, take the element immediately below it.
        if (z(a) === 0 || z(cells[i + other]) < z(a)) {
          if (!planes.has(z(a))) planes.set(z(a), [])
          planes.get(z(a)).push(a, b, c)
        }
      } else {
        for (let axis = 0; axis < 2; axis++) {
          const value = xyz[3 * a + axis]
          if (
            (value === 0 || value === 1) &&
            value === xyz[3 * b + axis] &&
            value === xyz[3 * c + axis]
          )
            sides.push(a, b, c)
        }
      }
    }
  }
  const heights = [...planes.keys()].sort((a, b) => a - b)
  if (
    heights[0] !== 0 ||
    heights.at(-1) !== 1 ||
    heights.some((v) => planes.get(v).length !== planes.get(0).length)
  )
    throw new Error('Expected complete horizontal layers')
  function section(height, cube) {
    const triangles = [...planes.get(height)]
    if (cube && height > 0) {
      triangles.push(...planes.get(0))
      for (let i = 0; i < sides.length; i += 3) {
        const a = sides[i],
          b = sides[i + 1],
          c = sides[i + 2]
        if (Math.max(z(a), z(b), z(c)) <= height) triangles.push(a, b, c)
      }
    }
    return new Uint32Array(triangles)
  }
  return { heights, section }
}
