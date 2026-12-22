# SPDX-FileCopyrightText: 2026 University of Strasbourg
# SPDX-License-Identifier: GPL-3.0-only
"""Evaluate the spherical-shell diffusion series. Python 3 and NumPy are sufficient.

Run in an empty directory to create the two analytical reference CSV files.
Radii use micrometres, times use seconds and concentration uses mM = mol/m³.
One mM µm³ is 1e-6 pmol. Both inventory and uptake refer to the full shell.
"""

import csv
from pathlib import Path

import numpy as np

A, B = 50.0, 70.0
D, H, C0 = 50.0, 500.0, 100.0
L = B - A
M0 = 4 * np.pi * (B**3 - A**3) / 3 * C0 * 1e-6


class Radial:
    """Summation for a Robin inner sphere and a reflecting outer sphere."""

    def __init__(self, count=2048):
        if not isinstance(count, int) or count < 2:
            raise ValueError("At least two modes are needed")
        self.count = count
        da = H * L / D
        alpha = da + L / A
        beta = L / B
        # Each interval n*pi < z < n*pi + pi/2 contains one positive root.
        # Bisect the phase in [0,pi/2] to avoid evaluating tan near its poles.
        starts = np.arange(count, dtype=float) * np.pi
        left = np.zeros(count)
        right = left + np.pi / 2
        for _ in range(55):
            mid = (left + right) / 2
            z = starts + mid
            residual = (z * z + alpha * beta) * np.sin(mid) - (alpha - beta) * z * np.cos(mid)
            left = np.where(residual < 0, mid, left)
            right = np.where(residual < 0, right, mid)
        z = starts + (left + right) / 2
        self.z = z
        self.rate = D * (z / L) ** 2
        self.ratio = beta / z
        # Integral on [0,1] of f² with f=cos(z(1-y))-(beta/z)sin(z(1-y)).
        norm = (1 + self.ratio**2) / 2 + (
            (1 - self.ratio**2) * np.sin(2 * z) / 4 - self.ratio * np.sin(z) ** 2
        ) / z
        dot = da * (np.cos(z) - self.ratio * np.sin(z)) / z**2
        self.coef = dot / norm
        self.mass = 4 * np.pi * L * A**2 * C0 * 1e-6 * dot * self.coef

    def weights(self, seconds):
        """Return modal decay factors at one positive time with a safe tail."""
        if not np.isfinite(seconds) or seconds <= 0:
            raise ValueError("Expected a finite positive time")
        if D * (self.count * np.pi / L) ** 2 * seconds < 30:
            raise ValueError("Increase the mode count for earlier times")
        return np.exp(-self.rate * seconds)

    def concentration(self, radii, seconds):
        """Return c(r,t) in mM at a scalar radius or array of radii within the shell."""
        r = np.asarray(radii, dtype=float)
        if not np.all(np.isfinite(r) & (r >= A) & (r <= B)):
            raise ValueError("The radius must belong to [50,70] micrometres")
        if seconds == 0:
            return np.full_like(r, C0)
        arg = (B - r[..., None]) * self.z / L
        values = np.cos(arg) - self.ratio * np.sin(arg)
        return C0 * A / r * (values @ (self.coef * self.weights(seconds)))

    def row(self, seconds):
        """Return probe, membrane, inventory and outward uptake for the full shell."""
        surface, probe, exterior = self.concentration([A, A + 0.5, B], seconds)
        amount = self.mass @ self.weights(seconds) if seconds else M0
        rate = 4 * np.pi * A**2 * H * surface * 1e-6
        return {
            "time": seconds,
            "membrane_mM": surface,
            "probe_mM": probe,
            "exterior_mM": exterior,
            "stock_pmol": amount,
            "absorbed_pmol": M0 - amount,
            "uptake_pmol_s": rate,
        }


def write_csv(path, rows):
    """Write an ASCII numeric table with named columns and refuse to replace a file."""
    with Path(path).open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def tables():
    """Evaluate the exact solution on the study time grid and on the final radial line."""
    model = Radial()
    history = [model.row(k / 40000) for k in range(41)]
    r = np.r_[np.linspace(50, 51, 101), np.arange(51.5, 70.1, 0.5)]
    final = model.concentration(r, 0.001)
    profile = [
        {"radius_um": radius, "distance_um": radius - A, "concentration_mM": value}
        for radius, value in zip(r, final, strict=True)
    ]
    return history, profile


if __name__ == "__main__":
    history, profile = tables()
    write_csv("reference.csv", history)
    write_csv("reference-1ms.csv", profile)
