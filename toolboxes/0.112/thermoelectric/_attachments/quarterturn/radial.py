# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Independent radial solution of a water-cooled annular conductor.

Use mm, S/mm, W/(mm K), W/(mm^2 K), K, A and V throughout. Run the file
with Python 3 to write radial.csv in the current directory. No solver data
or third-party libraries are required.
"""

import csv
from math import exp, isclose, log, pi

INNER, OUTER, DEPTH = 1.0, 2.0, 4.0
SIGMA, K, ALPHA, H, WATER = 58_000.0, 0.38, 0.0036, 0.08, 293.0
ANGLE, VOLTAGE = pi / 2, 0.05
G = VOLTAGE / ANGLE
SPAN = log(OUTER / INNER)


def constant(r):
    """Return the closed-form temperature (K) at radius r (mm)."""
    bi, be = K / (H * INNER), K / (H * OUTER)
    a = -SIGMA * G**2 / (2 * K)
    b = -a * SPAN * (SPAN + 2 * be) / (SPAN + bi + be)
    x = log(r / INNER)
    return WATER + b * bi + x * (b + a * x)


def step(state, dx, variable):
    """Advance T and q = k dT/dx by one RK4 step in x = log(r / INNER)."""

    def derivative(t, q):
        divisor = 1 + ALPHA * (t - WATER) if variable else 1.0
        k = K * t / WATER / divisor if variable else K
        return q / k, -(G**2) * SIGMA / divisor

    t, q = state
    a, b = derivative(t, q)
    c, d = derivative(t + dx * a / 2, q + dx * b / 2)
    e, f = derivative(t + dx * c / 2, q + dx * d / 2)
    g, h = derivative(t + dx * e, q + dx * f)
    return t + dx * (a + 2 * c + 2 * e + g) / 6, q + dx * (b + 2 * d + 2 * f + h) / 6


def trajectory(inner_temperature, n, variable):
    """Start with the inner film condition. Return pairs at equal steps in log radius."""
    state = inner_temperature, INNER * H * (inner_temperature - WATER)
    yield state
    for _ in range(n):
        state = step(state, SPAN / n, variable)
        yield state


def solve(n, variable=True):
    """Bisect the inner wall temperature to satisfy the outer Robin condition."""

    def mismatch(t):
        outer, flux = list(trajectory(t, n, variable))[-1]
        return flux + OUTER * H * (outer - WATER)

    low, high = WATER, 520.0
    assert mismatch(low) < 0 < mismatch(high)
    for _ in range(50):
        mid = (low + high) / 2
        if mismatch(mid) > 0:
            high = mid
        else:
            low = mid
    assert abs(mismatch(mid)) < 1e-10
    return list(trajectory(mid, n, variable))


def sample(solution, r, variable=True):
    """Take a partial step to the requested radius without linear interpolation."""
    x = log(r / INNER)
    width = SPAN / (len(solution) - 1)
    i = int(x / width)
    return step(solution[i], x - i * width, variable)[0]


def peak(solution, variable=True):
    """Locate the maximum at zero radial heat flow, within the bracketing step."""
    n = len(solution) - 1
    i = next(i for i, (_, q) in enumerate(solution) if q <= 0) - 1
    left, right = 0.0, SPAN / n
    for _ in range(42):
        mid = (left + right) / 2
        if step(solution[i], mid, variable)[1] > 0:
            left = mid
        else:
            right = mid
    return INNER * exp(i * SPAN / n + mid), step(solution[i], mid, variable)[0]


def measures(solution, variable):
    """Use Simpson integration for current and the two boundary temperatures for losses."""
    n = len(solution) - 1
    assert n % 2 == 0
    conductivity = [
        SIGMA / (1 + ALPHA * (t - WATER)) if variable else SIGMA for t, _ in solution
    ]
    integral = (
        SPAN
        / (3 * n)
        * (
            conductivity[0]
            + conductivity[-1]
            + 4 * sum(conductivity[1::2])
            + 2 * sum(conductivity[2:-1:2])
        )
    )
    current = DEPTH * G * integral
    inner = H * DEPTH * ANGLE * INNER * (solution[0][0] - WATER)
    outer = H * DEPTH * ANGLE * OUTER * (solution[-1][0] - WATER)
    assert isclose(current * VOLTAGE, inner + outer, rel_tol=1e-9)
    radius, maximum = peak(solution, variable)
    return {
        "current_A": current,
        "power_W": VOLTAGE * current,
        "inner_W": inner,
        "outer_W": outer,
        "maximum_K": maximum,
        "radius_mm": radius,
        "inner_K": solution[0][0],
        "outer_K": solution[-1][0],
    }


def main():
    """Check signs, energy, the constant solution and step refinement before export."""
    radii = [INNER + i * (OUTER - INNER) / 200 for i in range(201)]
    for variable in (False, True):
        previous = solve(128, variable)
        solution = solve(256, variable)
        coarse = measures(previous, variable)
        fine = measures(solution, variable)
        assert all(isclose(coarse[key], x, rel_tol=1e-9) for key, x in fine.items())
        delta = max(
            abs(sample(previous, r, variable) - sample(solution, r, variable))
            for r in radii
        )
        assert delta < 1e-7
        if not variable:
            assert (
                max(abs(constant(r) - sample(solution, r, False)) for r in radii) < 1e-9
            )
            assert isclose(fine["current_A"], SIGMA * DEPTH * G * SPAN, rel_tol=1e-12)
        print(
            "variable" if variable else "constant", fine, "temperature_change_K", delta
        )
    with open("radial.csv", "w", newline="", encoding="utf-8") as fp:
        out = csv.writer(fp, lineterminator="\n")
        out.writerow(("radius_mm", "constant_K", "variable_K"))
        for r in radii:
            out.writerow(
                (f"{r:.3f}", f"{constant(r):.9f}", f"{sample(solution, r):.9f}")
            )


if __name__ == "__main__":
    main()
