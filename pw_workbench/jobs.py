"""The four job types, as chains of steps."""
from __future__ import annotations
from . import inputs

JOBS = {
 "scf":    {"label": "SCF",         "steps": ["scf"]},
 "relax":  {"label": "Relax",       "steps": ["relax"]},
 "vcr":    {"label": "VC-Relax",    "steps": ["vcr"]},
 "bands":  {"label": "Bands",       "steps": ["scf", "bands", "bands.x"]},
 "dos":    {"label": "DOS",         "steps": ["scf", "nscf", "dos.x"]},
 "pdos":   {"label": "PDOS",        "steps": ["scf", "nscf", "projwfc.x"]},
 "conv":   {"label": "Convergence", "steps": ["scf_cut"]},
}

# The order he reads in the Job list: Relax first, then VC-Relax, then SCF, DOS,
# Bands, and the rest. The default selection stays SCF.
ORDER = ["relax", "vcr", "scf", "dos", "bands", "pdos", "conv"]


def build(st, p, job):
    """Return the steps for a job: name, input text, executable."""
    steps = []
    chain = JOBS[job]["steps"]
    for i, step in enumerate(chain, start=1):
        name = "%02d_%s" % (i, step.replace(".", "_"))
        if step == "scf":
            steps.append({"name": name, "input": inputs.scf(st, p, "scf"), "exe": "pw.x"})
        elif step == "relax":
            steps.append({"name": name, "input": inputs.scf(st, p, "relax"), "exe": "pw.x"})
        elif step == "vcr":
            steps.append({"name": name, "input": inputs.vc_relax(st, p), "exe": "pw.x"})
        elif step == "nscf":
            steps.append({"name": name, "input": inputs.nscf(st, p), "exe": "pw.x"})
        elif step == "bands":
            steps.append({"name": name, "input": inputs.bands(st, p), "exe": "pw.x"})
        elif step == "bands.x":
            steps.append({"name": name, "input": inputs.bands_post(p), "exe": "bands.x"})
        elif step == "dos.x":
            steps.append({"name": name, "input": inputs.dos_post(p), "exe": "dos.x"})
        elif step == "projwfc.x":
            steps.append({"name": name, "input": inputs.pdos_post(p), "exe": "projwfc.x"})
        elif step == "scf_cut":
            steps = []
            for cut in p.get("conv_cutoffs") or [30, 40, 50, 60, 70]:
                q = dict(p); q["ecutwfc"] = float(cut)
                ratio = (p.get("ecutrho") or 4*cut) / max(p.get("ecutwfc") or cut, 1e-9)
                q["ecutrho"] = round(cut * max(ratio, 4.0), 1)
                steps.append({"name": "%02d_scf_%dRy" % (len(steps)+1, cut),
                              "input": inputs.scf(st, q, "scf"), "exe": "pw.x"})
    return steps
