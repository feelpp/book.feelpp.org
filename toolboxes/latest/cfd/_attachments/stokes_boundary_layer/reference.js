// SPDX-License-Identifier: MIT
// Stokes' second problem for this study: U0 = 1 m/s, f = 1 Hz, nu = 1 m²/s.
// These constants and eigenmodes match finite() in the stokes-layer archive.
const omega = 2 * Math.PI
const k = Math.sqrt(Math.PI)
const H = 5

export function periodic(y, t) {
  const phase = k * y
  return Math.exp(-phase) * Math.sin(omega * t - phase)
}

// cosh((1+i) k y) as a pair of real and imaginary parts.
function complexCosh(y) {
  const a = k * y
  return [Math.cosh(a) * Math.cos(a), Math.sinh(a) * Math.sin(a)]
}

// Factor out the height-dependent terms once. At each frame the decaying
// sine modes cancel the initial motion of the finite-layer harmonic solution.
export function finiteLayer(heights) {
  const [re, im] = complexCosh(H)
  const norm = re * re + im * im
  const harmonic = heights.map((y) => {
    const [a, b] = complexCosh(H - y)
    return [(a * re + b * im) / norm, (b * re - a * im) / norm]
  })
  const modes = Array.from({ length: 120 }, (_, n) => {
    const w = ((n + 0.5) * Math.PI) / H
    const amplitude = (2 * w * omega) / (H * (w ** 4 + omega ** 2))
    return { decay: w ** 2, shape: heights.map((y) => amplitude * Math.sin(w * y)) }
  })
  return (t) => {
    const values = new Float64Array(heights.length)
    if (t === 0) return values
    const s = Math.sin(omega * t)
    const c = Math.cos(omega * t)
    for (let j = 0; j < values.length; j++) values[j] = harmonic[j][0] * s + harmonic[j][1] * c
    for (const { decay, shape } of modes) {
      const weight = Math.exp(-decay * t)
      if (weight < 1e-16) break
      for (let j = 0; j < values.length; j++) values[j] += weight * shape[j]
    }
    return values
  }
}
