# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Independent early-time check of the radial series on both archived grids."""

import numpy as np
from radial import C0, M0, A, D, H, Radial
from scipy.special import erfc, erfcx


def far_boundary(r, t):
    """Robin sphere in an unbounded medium at initially uniform concentration."""
    beta = H / D + 1 / A
    s = np.sqrt(D * t)
    eta = (r - A) / (2 * s)
    term = erfc(eta) - np.exp(-(eta**2)) * erfcx(eta + beta * s)
    return C0 * (1 - A * H / (r * D * beta) * term)


def verify():
    exact, reduced = Radial(), Radial(1024)
    radii = np.r_[np.linspace(50, 51, 101), np.arange(51.5, 70.1, 0.5)]
    np.testing.assert_array_equal(exact.concentration(radii, 0), C0)
    np.testing.assert_equal(exact.row(0)["stock_pmol"], M0)
    errors = []
    for t in np.arange(1, 41) / 40000:
        c = exact.concentration(radii, t)
        errors.append(
            [
                max(abs(c - reduced.concentration(radii, t))),
                max(abs(c - far_boundary(radii, t))),
                abs(exact.row(t)["uptake_pmol_s"] - exact.mass @ (exact.weights(t) * exact.rate)),
            ]
        )
    np.testing.assert_allclose(errors, 0, rtol=0, atol=2e-9)
    print(
        "Largest truncation difference (mM), far-boundary difference (mM) and rate difference (pmol/s)"
    )
    print(np.max(errors, axis=0))


if __name__ == "__main__":
    verify()
