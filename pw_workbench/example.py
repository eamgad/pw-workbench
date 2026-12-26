"""The built-in example, and the two small helpers the window needs from it."""
from __future__ import annotations
import re
import shlex
import subprocess

SI_EXAMPLE = {"comment": "silicon, diamond structure, a = 5.43 A (fcc primitive cell)",
              "cell": [[0.0, 2.715, 2.715], [2.715, 0.0, 2.715], [2.715, 2.715, 0.0]],
              "atoms": [("Si", 0.0, 0.0, 0.0), ("Si", 1.3575, 1.3575, 1.3575)]}


def upf_cutoffs(path, wrapper=""):
    """Read the suggested cutoffs a UPF header states, if it states them."""
    head = None
    wrapper = (wrapper or "").strip()
    if wrapper:
        try:
            r = subprocess.run(shlex.split(wrapper) + ["head", "-c", "40000", path],
                               capture_output=True, text=True, timeout=25)
            if r.returncode == 0:
                head = r.stdout
        except (OSError, subprocess.SubprocessError):
            head = None
    else:
        try:
            with open(path, encoding="utf-8", errors="replace") as fh:
                head = fh.read(40000)
        except OSError:
            head = None
    if head is None:
        return None, None, None
    kind = "US" if re.search(r"ultrasoft|UltraSoft", head) else ("PAW" if re.search(r"\bPAW\b", head) else "NC")

    def grab(pattern):
        m = re.search(pattern, head, re.I)
        return float(m.group(1)) if m else None
    wfc = grab(r"cutoff for wavefunctions\s*[:=]\s*([\d.]+)")
    rho = grab(r"cutoff for charge density\s*[:=]\s*([\d.]+)")
    return wfc, rho, kind


def _inverse(m):
    (a, b, c), (d, e, f), (g, h, i) = m
    det = a * (e * i - f * h) - b * (d * i - f * g) + c * (d * h - e * g)
    if abs(det) < 1e-12:
        raise ValueError("the cell is singular")
    return [[(e * i - f * h) / det, (c * h - b * i) / det, (b * f - c * e) / det],
            [(f * g - d * i) / det, (a * i - c * g) / det, (c * d - a * f) / det],
            [(d * h - e * g) / det, (b * g - a * h) / det, (a * e - b * d) / det]]
