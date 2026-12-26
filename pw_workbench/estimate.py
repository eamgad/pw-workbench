"""How big this calculation is, before it runs.

Arithmetic only: a sphere in reciprocal space, times the bands, times the
buffers the solver needs. Labelled as an estimate everywhere it is shown,
because on a version that prints its own memory line the program's number is
the one to trust, and on 6.7 there is no line at all.
"""
from __future__ import annotations
import math

BOHR3_PER_A3 = 0.1481847  # 1 bohr = 0.529177 Angstrom

def plane_waves(volume_a3, ecutwfc_ry):
    if volume_a3 <= 0 or ecutwfc_ry <= 0: return 0
    vol_b = volume_a3 / BOHR3_PER_A3
    kmax = math.sqrt(ecutwfc_ry)          # Ry, bohr^-1
    return int(vol_b * kmax**3 / (6.0 * math.pi**2))

def estimate(volume_a3, ecutwfc, nbands, nkpoints=1, buffers=3):
    npw = plane_waves(volume_a3, ecutwfc)
    wf = npw * nbands * 16 * max(1, nkpoints)
    peak = wf * buffers
    return {
        "plane_waves": npw,
        "wavefunction_bytes": wf,
        "peak_bytes": peak,
        "nkpoints": max(1, nkpoints),
        "basis": "estimated",
    }

def fmt_bytes(n):
    for unit in ("B","kB","MB","GB","TB"):
        if n < 1024 or unit == "TB":
            return ("%.0f %s" % (n, unit)) if unit in ("B","kB") else ("%.1f %s" % (n, unit))
        n /= 1024.0

def fits(peak_bytes, available_bytes, margin=0.85):
    return peak_bytes <= available_bytes * margin
