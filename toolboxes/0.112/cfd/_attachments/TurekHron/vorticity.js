// SPDX-FileCopyrightText: 2026 University of Strasbourg
// SPDX-License-Identifier: GPL-3.0-only

// Signed curl of a linear velocity interpolant. Geometry stores XYZ triples,
// VTK triangles store [3, i, j, k] and velocity stores u followed by v.
export function curl(xyz, triangles, frame) {
  const n = xyz.length / 3
  const omega = new Float32Array(triangles.length / 4)
  for (let cell = 0; cell < omega.length; cell++) {
    const start = 4 * cell
    const i = triangles[start + 1]
    const j = triangles[start + 2]
    const k = triangles[start + 3]
    const dx1 = xyz[3*j] - xyz[3*i]
    const dy1 = xyz[3*j+1] - xyz[3*i+1]
    const dx2 = xyz[3*k] - xyz[3*i]
    const dy2 = xyz[3*k+1] - xyz[3*i+1]
    const det = dx1 * dy2 - dy1 * dx2
    const dv = (frame[n+j] - frame[n+i]) * dy2 - (frame[n+k] - frame[n+i]) * dy1
    const du = dx1 * (frame[k] - frame[i]) - dx2 * (frame[j] - frame[i])
    omega[cell] = (dv - du) / det
  }
  return omega
}
