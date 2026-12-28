"""Reading a run folder back: what ran, from which files, and the cell it used.

A run folder is plain files -- 01_scf.in, 01_scf.out, versions.txt, log.txt --
so opening one again needs nothing but a reader. This module is that reader,
kept out of the window so it can be checked against a real folder without a
display. Nothing here writes: opening a run is read-only by construction.
"""
from __future__ import annotations
import datetime, os, re

from .parse import _inverse, parse_out
from .structure import bravais, cell_from_abc, cell_volume

BOHR = 0.529177210903           # angstrom per bohr, CODATA 2018
STAMP = re.compile(r"^(\d{4})-(\d{2})-(\d{2})_(\d{2})(\d{2})_(\d{2})$")

JOB_LABEL = {"scf": "SCF", "relax": "Relax", "vcr": "VC-Relax", "bands": "Bands",
             "dos": "DOS", "pdos": "PDOS", "conv": "Convergence"}

CARD_HEAD = re.compile(r"^[A-Z][A-Z0-9_]{2,}\b")


# ---------------------------------------------------------------- input file
def strip_comments(text):
    """Drop QE's ! and # comments, keeping anything inside quotes."""
    out = []
    for line in text.splitlines():
        keep, quote = [], None
        for ch in line:
            if quote:
                keep.append(ch)
                if ch == quote:
                    quote = None
            elif ch in "'\"":
                quote = ch
                keep.append(ch)
            elif ch in "!#":
                break
            else:
                keep.append(ch)
        out.append("".join(keep))
    return "\n".join(out)


def _num(text, name, default=None):
    m = re.search(r"\b%s\s*=\s*([-+]?\d*\.?\d+(?:[EeDd][-+]?\d+)?)" % re.escape(name),
                  text, re.I)
    if not m:
        return default
    try:
        return float(m.group(1).replace("D", "E").replace("d", "e"))
    except ValueError:
        return default


def _word(text, name, default=""):
    m = re.search(r"\b%s\s*=\s*['\"]?([\w.\-+/]+)" % re.escape(name), text, re.I)
    return m.group(1) if m else default


def _card(text, name):
    """The card's own line and the lines under it, up to the next card."""
    lines = text.splitlines()
    for i, line in enumerate(lines):
        head = line.strip()
        if not head.upper().startswith(name):
            continue
        body = []
        for nxt in lines[i + 1:]:
            t = nxt.strip()
            if not t:
                continue
            if t.startswith(("&", "/")) or CARD_HEAD.match(t):
                break
            body.append(t)
        return head, body
    return None, []


def _unit(head, default):
    """The unit written on a card: crystal, angstrom, bohr or alat."""
    low = (head or "").lower()
    for name in ("crystal", "angstrom", "bohr", "alat"):
        if name in low:
            return name
    if "ang" in low:
        return "angstrom"
    return default


def _three(body):
    rows = []
    for line in body[:3]:
        parts = line.replace(",", " ").split()
        try:
            rows.append([float(parts[0]), float(parts[1]), float(parts[2])])
        except (IndexError, ValueError):
            return None
    return rows if len(rows) == 3 else None


def cell_from_namelist(text):
    """The cell from celldm() or A/B/C and ibrav, for inputs written that way."""
    ibrav = int(_num(text, "ibrav", 0) or 0)
    celldm = [None] * 6
    for i in range(1, 7):
        celldm[i - 1] = _num(text, "celldm(%d)" % i)
    a = _num(text, "A"); b = _num(text, "B"); c = _num(text, "C")
    if ibrav == 0:
        raise ValueError("ibrav = 0 and no CELL_PARAMETERS card: this input names no cell")
    if ibrav < 0:
        raise ValueError("ibrav = %d (a non-primitive setting) is not rebuilt here; "
                         "the input file is the record of it" % ibrav)
    import math
    if celldm[0]:
        # celldm() lengths are bohr; celldm(2) and celldm(3) are b/a and c/a ratios
        a = celldm[0] * BOHR
        b = a * (celldm[1] or 1.0)
        c = a * (celldm[2] or 1.0)
        cosab = celldm[3] if celldm[3] is not None else 0.0
    else:
        if not a:
            raise ValueError("this input has neither CELL_PARAMETERS nor celldm(1)/A")
        b = b or a
        c = c or a
        cosab = 0.0
    if ibrav == 1:
        return cell_from_abc(a, a, a, 90.0, 90.0, 90.0)
    if ibrav == 2:                       # fcc
        return cell_from_abc(a, a, a, 60.0, 60.0, 60.0)
    if ibrav == 3:                       # bcc
        return cell_from_abc(a, a, a, 109.4712206, 109.4712206, 109.4712206)
    if ibrav == 4:                       # hexagonal
        return cell_from_abc(a, a, c, 90.0, 90.0, 120.0)
    if ibrav == 6:                       # tetragonal
        return cell_from_abc(a, a, c, 90.0, 90.0, 90.0)
    if ibrav == 8:                       # orthorhombic
        return cell_from_abc(a, b, c, 90.0, 90.0, 90.0)
    if ibrav == 12:                      # monoclinic, cos(gamma) in celldm(4)
        gamma = math.degrees(math.acos(max(-1.0, min(1.0, cosab))))
        return cell_from_abc(a, b, c, 90.0, 90.0, gamma)
    raise ValueError("ibrav = %d is not rebuilt here; the input file is the record of it" % ibrav)


def read_input(text):
    """Everything worth having from one input file, in angstrom and fractional."""
    t = strip_comments(text)
    d = {"prefix": _word(t, "prefix", "pw"),
         "calculation": _word(t, "calculation", "scf"),
         "pseudo_dir": _word(t, "pseudo_dir", ""),
         "outdir": _word(t, "outdir", ""),
         "ecutwfc": _num(t, "ecutwfc"), "ecutrho": _num(t, "ecutrho"),
         "occupations": _word(t, "occupations", ""), "smearing": _word(t, "smearing", ""),
         "degauss": _num(t, "degauss"), "nbnd": _num(t, "nbnd"),
         "nat": _num(t, "nat"), "ntyp": _num(t, "ntyp"),
         "cell_dofree": _word(t, "cell_dofree", ""), "press": _num(t, "press"),
         "conv_thr": _num(t, "conv_thr"), "nstep": _num(t, "nstep"),
         "etot_conv_thr": _num(t, "etot_conv_thr"), "forc_conv_thr": _num(t, "forc_conv_thr"),
         "tstress": "tstress" in t.lower(), "tprnfor": "tprnfor" in t.lower()}
    # cell
    head, body = _card(t, "CELL_PARAMETERS")
    cell, note = None, ""
    if head:
        rows = _three(body)
        if rows:
            unit = _unit(head, "alat")
            scale = {"angstrom": 1.0, "bohr": BOHR}.get(unit)
            if unit == "alat":
                celldm1 = _num(t, "celldm(1)") or (_num(t, "A") or 0.0) / BOHR
                scale = (celldm1 or 0.0) * BOHR
            if scale:
                cell = [[v * scale for v in row] for row in rows]
                note = "CELL_PARAMETERS in %s" % unit
    if cell is None:
        try:
            cell = cell_from_namelist(t)
            note = "cell rebuilt from ibrav and %s" % ("celldm()" if _num(t, "celldm(1)")
                                                       else "A/B/C")
        except ValueError as exc:
            # a bands.x or dos.x input has no cell at all, and that is not an error
            if "&SYSTEM" in t.upper():
                cell, note = None, str(exc)
            else:
                cell, note = None, "this is a %s input: it has no cell of its own" % exe_for(text)
    # atoms
    head, body = _card(t, "ATOMIC_POSITIONS")
    atoms = []
    if head:
        unit = _unit(head, "alat")
        inv = _inverse(cell)
        scale = {"angstrom": 1.0, "bohr": BOHR}.get(unit)
        if unit == "alat":
            celldm1 = _num(t, "celldm(1)") or (_num(t, "A") or 0.0) / BOHR
            scale = (celldm1 or 0.0) * BOHR
        for line in body:
            parts = line.replace(",", " ").split()
            if len(parts) < 4:
                continue
            try:
                x, y, z = float(parts[1]), float(parts[2]), float(parts[3])
            except ValueError:
                continue
            sym = parts[0][0].upper() + parts[0][1:].lower()
            if unit == "crystal":
                atoms.append((sym, x, y, z))
            else:
                x, y, z = x * (scale or 1.0), y * (scale or 1.0), z * (scale or 1.0)
                atoms.append((sym, *[sum(inv[i][j] * (x, y, z)[j] for j in range(3))
                                     for i in range(3)]))
    if not atoms:
        # celldm/ibrav inputs carry their positions in tau(), in crystal units
        tau = re.search(r"\btau\s*\(\s*1\s*\)\s*=\s*([^\n/]+)", t)
        if tau:
            vals = [float(v) for v in re.findall(r"[-+]?\d*\.?\d+(?:[EeDd][-+]?\d+)?",
                                                 tau.group(1))[:3]]
            if len(vals) == 3:
                atoms = [("X", vals[0], vals[1], vals[2])]
    # k points
    khead, kbody = _card(t, "K_POINTS")
    d["kpoints"] = None
    if khead:
        low = khead.lower()
        if "automatic" in low and kbody:
            parts = kbody[0].split()
            try:
                d["kpoints"] = {"kind": "automatic",
                                "grid": [int(float(parts[0])), int(float(parts[1])),
                                         int(float(parts[2]))],
                                "shift": [float(x) for x in parts[3:6]]}
            except (IndexError, ValueError):
                d["kpoints"] = {"kind": "automatic", "grid": None}
        elif kbody:
            try:
                count = int(float(kbody[0].split()[0]))
            except (IndexError, ValueError):
                count = 0
            rows = kbody[1:1 + count]
            weights = []
            for row in rows:
                parts = row.split()
                if len(parts) >= 4:
                    try:
                        weights.append(int(float(parts[3])))
                    except ValueError:
                        pass
            d["kpoints"] = {"kind": low.split()[0] if low.split() else "list",
                            "count": count, "lines": rows, "weights": weights}
    d["cell"], d["cell_note"], d["atoms"] = cell, note, atoms
    return d


def structure_from_input(text, source=""):
    """The cell and the atoms an input file describes, in the window's own shape."""
    d = read_input(text)
    if not d["cell"]:
        raise ValueError(d["cell_note"] or "this input names no cell")
    if not d["atoms"]:
        raise ValueError("this input has no ATOMIC_POSITIONS card to rebuild the atoms from")
    st = {"cell": d["cell"], "atoms": d["atoms"],
          "comment": "rebuilt from %s" % (os.path.basename(source) or "an input file"),
          "path": "%s (rebuilt from the input, not loaded from a file)" % (source or "input"),
          "lattice": bravais(d["cell"]), "volume": cell_volume(d["cell"])}
    return st, d


# ---------------------------------------------------------------- run folders
def exe_for(text):
    """Which program reads this input, from the namelist it starts with."""
    head = strip_comments(text).upper()
    if "&BANDS" in head:
        return "bands.x"
    if "&DOS" in head:
        return "dos.x"
    if "&PROJWFC" in head:
        return "projwfc.x"
    return "pw.x"


def steps_in(folder):
    """Every step the folder holds, in the order it ran, with what it wrote."""
    names = sorted(f[:-3] for f in os.listdir(folder) if f.endswith(".in"))
    steps = []
    for name in names:
        inp = os.path.join(folder, name + ".in")
        out = os.path.join(folder, name + ".out")
        try:
            with open(inp, encoding="utf-8", errors="replace") as fh:
                text = fh.read()
        except OSError:
            text = ""
        steps.append({"name": name, "exe": exe_for(text), "input": text,
                      "in": inp, "out": out if os.path.exists(out) else None,
                      "has_out": os.path.exists(out)})
    return steps


def _tail(path, size=14000):
    try:
        with open(path, "rb") as fh:
            fh.seek(0, os.SEEK_END)
            end = fh.tell()
            fh.seek(max(0, end - size))
            return fh.read().decode("utf-8", "replace")
    except OSError:
        return ""


def _when(folder):
    name = os.path.basename(folder.rstrip(os.sep))
    m = STAMP.match(name)
    if m:
        try:
            return datetime.datetime(*(int(g) for g in m.groups()))
        except ValueError:
            pass
    try:
        return datetime.datetime.fromtimestamp(os.path.getmtime(folder))
    except OSError:
        return None


def _versions(folder):
    out = {}
    try:
        with open(os.path.join(folder, "versions.txt"), encoding="utf-8", errors="replace") as fh:
            for line in fh:
                parts = line.split(None, 1)
                if len(parts) == 2:
                    out[parts[0].strip().lower()] = parts[1].strip()
    except OSError:
        pass
    return out


def guess_job(steps):
    names = " ".join(s["name"] for s in steps).lower()
    calcs = " ".join(s["input"].lower() for s in steps)
    if "bands_x" in names or "bands.x" in " ".join(s["exe"] for s in steps):
        return "bands"
    if "dos_x" in names or "dos.x" in " ".join(s["exe"] for s in steps):
        return "dos"
    if "projwfc" in names:
        return "pdos"
    if "scf_cut" in names or "scf_3" in names:
        return "conv"
    if "vc-relax" in calcs or "vc_relax" in names:
        return "vcr"
    if "relax" in calcs or "relax" in names:
        return "relax"
    return "scf"


def describe(folder):
    """One row of the picker: when, what job, which prefix, how it ended."""
    steps = steps_in(folder)
    v = _versions(folder)
    job = (v.get("job") or "").strip().lower() or guess_job(steps)
    prefix = ""
    for s in steps:
        prefix = read_input(s["input"]).get("prefix") or ""
        if prefix:
            break
    when = _when(folder)
    status, detail, wall = "empty", "", 0.0
    if not steps:
        status, detail = "no input files", "this folder holds no .in file"
    else:
        missing = [s["name"] for s in steps if not s["has_out"]]
        last = steps[-1]
        text = _tail(last["out"]) if last["has_out"] else ""
        r = parse_out(text) if text else {}
        for s in steps:
            if s["has_out"]:
                wall += (parse_out(_tail(s["out"], 20000)).get("wall_s") or 0.0)
        if missing:
            status = "unfinished"
            detail = "%s.out was never written" % missing[0]
        elif r.get("status") != "Terminated normally":
            status = "unfinished"
            detail = "%s: %s" % (last["name"], r.get("status") or "no JOB DONE line")
        else:
            status = "finished"
            if r.get("scf_iterations"):
                detail = "SCF converged in %d iterations" % r["scf_iterations"]
            elif r.get("relax_converged"):
                detail = "BFGS converged in %d steps" % r.get("relax_steps", 0)
            elif "energy_ry" in r:
                detail = "total energy %.6f Ry" % r["energy_ry"]
            else:
                detail = "JOB DONE"
    return {"path": folder, "name": os.path.basename(folder.rstrip(os.sep)),
            "when": when, "when_text": when.strftime("%Y-%m-%d %H:%M") if when else "?",
            "job": job, "job_label": JOB_LABEL.get(job, job.upper() or "?"),
            "prefix": prefix or "?", "status": status, "detail": detail,
            "took": fmt_seconds(wall), "steps": steps,
            "structure": v.get("structure") or "", "versions": v}


def fmt_seconds(seconds):
    seconds = int(seconds or 0)
    if seconds <= 0:
        return "-"
    if seconds < 60:
        return "%ds" % seconds
    if seconds < 3600:
        return "%dm" % (seconds // 60)
    return "%dh%02dm" % (seconds // 3600, (seconds % 3600) // 60)


def scan(root):
    """Every run folder under root, newest first. Never raises on a bad folder."""
    runs = []
    try:
        names = sorted(os.listdir(root))
    except OSError:
        return runs
    for name in names:
        path = os.path.join(root, name)
        if not os.path.isdir(path):
            continue
        try:
            runs.append(describe(path))
        except Exception as exc:                     # noqa: BLE001 - one bad folder, not all
            runs.append({"path": path, "name": name, "when": _when(path),
                         "when_text": "?", "job": "", "job_label": "?",
                         "prefix": "?", "status": "unreadable", "detail": str(exc),
                         "took": "-", "steps": [], "structure": "", "versions": {}})
    runs.sort(key=lambda r: (r["when"] or datetime.datetime.min), reverse=True)
    return runs


# ---------------------------------------------------------------- what the window needs
class PastRun:
    """Enough of a run for the Output, Summary and Plot panes to work unchanged."""

    def __init__(self, info):
        self.root = info["path"]
        self.steps = info["steps"]
        self.status = "done" if info["status"] == "finished" else "past"
        self.results = {s["name"]: {"out": s["out"]} for s in self.steps if s["has_out"]}
        self.current = self.steps[-1]["name"] if self.steps else None
        self.info = info


def step_output_text(step):
    """A step's output, or a plain statement of why there is none."""
    if not step["has_out"]:
        return ("no output for %s\n\n%s.out was never written. The run stopped before this "
                "step, or it is still going." % (step["name"], step["name"]))
    try:
        with open(step["out"], encoding="utf-8", errors="replace") as fh:
            text = fh.read()
    except OSError as exc:
        return "cannot read %s\n\n%s" % (step["out"], exc)
    if "JOB DONE" not in text:
        return ("%s\n\n--- this file ends without JOB DONE, so the run was interrupted or "
                "crashed. Everything above it was printed; the energy, if any, is the last "
                "guess, not an answer. ---" % text)
    return text


def params_from(info):
    """The form's parameters, read back from the input files that produced the run."""
    first = info["steps"][0] if info["steps"] else None
    d = read_input(first["input"]) if first else {}
    cutoffs = []
    for s in info["steps"]:
        e = read_input(s["input"]).get("ecutwfc")
        if e and e not in cutoffs:
            cutoffs.append(e)
    kp = d.get("kpoints") or {}
    return {"prefix": d.get("prefix") or "pw",
            "pseudo_dir": d.get("pseudo_dir") or "",
            "ecutwfc": d.get("ecutwfc") or 40.0,
            "ecutrho": d.get("ecutrho") or (d.get("ecutwfc") or 40.0) * 4.0,
            "nbnd": int(d.get("nbnd") or 8),
            "nk": list(kp.get("grid") or [1, 1, 1]),
            "occupations": d.get("occupations") or "fixed",
            "smearing": d.get("smearing") or "gaussian",
            "degauss": d.get("degauss") or 0.01,
            "cell_dofree": d.get("cell_dofree") or "all",
            "press": d.get("press") or 0.0,
            "conv_thr": d.get("conv_thr") or 1e-8,
            "nstep": int(d.get("nstep") or 100),
            "etot_conv_thr": d.get("etot_conv_thr") or 1e-5,
            "forc_conv_thr": d.get("forc_conv_thr") or 1e-4,
            "conv_cutoffs": cutoffs if info.get("job") == "conv" else [30, 40, 50, 60, 70],
            "path_npts": 30, "path_labels": [], "path_points": []}
