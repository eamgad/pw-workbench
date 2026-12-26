"""Finding Quantum ESPRESSO on this machine, and asking it what it is."""
from __future__ import annotations
import glob, os, re, shlex, shutil, subprocess

NAMES = ("pw.x", "bands.x", "dos.x", "projwfc.x")

def _candidates():
    home = os.path.expanduser("~")
    roots = [os.path.join(home, "q-e", "bin")]
    roots += sorted(glob.glob(os.path.join(home, "q-e*", "bin")))
    roots += sorted(glob.glob(os.path.join(home, "espresso*", "bin")))
    roots += ["/usr/local/bin", "/usr/bin", "/opt/bin"]
    seen, out = set(), []
    for r in roots:
        if r not in seen:
            seen.add(r); out.append(r)
    return out

def search_order():
    """Where to look, in order. A build in the home directory beats the
    distribution package: the archive's 6.7 is older than anything a user
    compiled, and on this user's machine it is also broken."""
    home = os.path.expanduser("~")
    dirs = [os.path.join(home, "q-e", "bin")]
    dirs += sorted(glob.glob(os.path.join(home, "q-e*", "bin")))
    dirs += sorted(glob.glob(os.path.join(home, "espresso*", "bin")))
    dirs += ["/usr/local/bin", "/opt/bin"]
    return dirs

def find_binaries(settings=None):
    """Explicit settings first, then home builds, then PATH, then the system."""
    settings = settings or {}
    found = {}
    if (settings.get("wrapper") or "").strip():
        # the programs live on the other side of wsl.exe: a local file check
        # would be meaningless, so take the paths as they were typed
        for key, name in (("pw", "pw.x"), ("bands", "bands.x"), ("dos", "dos.x"),
                          ("projwfc", "projwfc.x")):
            v = (settings.get(key) or "").strip()
            if v:
                found[name] = v
        return found
    for key, name in (("pw","pw.x"), ("bands","bands.x"), ("dos","dos.x"), ("projwfc","projwfc.x")):
        chosen = (settings.get(key) or "").strip()
        if chosen and os.path.isfile(chosen) and os.access(chosen, os.X_OK):
            found[name] = chosen
    # siblings of an explicitly chosen binary come from the same directory
    extra = []
    for key in ("pw","bands","dos","projwfc","mpirun"):
        v = (settings.get(key) or "").strip()
        if v and os.path.dirname(v) and os.path.dirname(v) not in extra:
            extra.append(os.path.dirname(v))
    for name in NAMES:
        if found.get(name): continue
        for r in extra + search_order():
            cand = os.path.join(r, name)
            if os.path.isfile(cand) and os.access(cand, os.X_OK):
                found[name] = cand; break
        if not found.get(name):
            found[name] = shutil.which(name)
    return found

VERSION_RE = re.compile(r"Program\s+\w+\s+v\.([0-9][^\s]*)", re.I)

def probe_version(binary, timeout=25, wrapper=""):
    """Run the binary with empty input and read its banner."""
    if not binary: return None
    cmd = shlex.split(wrapper) + [binary] if (wrapper or "").strip() else [binary]
    try:
        r = subprocess.run(cmd, input="", capture_output=True, text=True, timeout=timeout)
        text = (r.stdout or "") + (r.stderr or "")
    except Exception:
        return None
    m = VERSION_RE.search(text)
    return m.group(1) if m else None

def mpirun():
    return shutil.which("mpirun") or shutil.which("mpiexec") or shutil.which("mpiexec")

def cores():
    try:
        return len(os.sched_getaffinity(0))
    except Exception:
        return os.cpu_count() or 1

def total_memory_bytes():
    try:
        with open("/proc/meminfo") as fh:
            for line in fh:
                if line.startswith("MemTotal:"):
                    return int(line.split()[1]) * 1024
    except Exception:
        pass
    return 0

def is_wsl():
    """Three signals; the kernel string is the one that survives a stripped environment."""
    signals = []
    try:
        with open("/proc/sys/kernel/osrelease") as fh:
            rel = fh.read().strip().lower()
        if "microsoft" in rel:
            signals.append("kernel:%s" % rel)
    except Exception:
        pass
    if os.environ.get("WSL_DISTRO_NAME"):
        signals.append("WSL_DISTRO_NAME")
    if os.environ.get("WSL_INTEROP"):
        signals.append("WSL_INTEROP")
    return signals

def pseudo_dirs():
    home = os.path.expanduser("~")
    cands = [os.environ.get("PWWB_PSEUDO") or "",
             "/usr/share/espresso/pseudo",
             os.path.join(home, "q-e", "pseudo"),
             os.path.join(home, "espresso", "pseudo")]
    return [c for c in cands if os.path.isdir(c)]

def list_pseudos(directory, wrapper=""):
    """The .upf files in a folder. With a wrapper (WSL) the folder is read on
    the other side, where the programs actually run."""
    if not directory:
        return []
    wrapper = (wrapper or "").strip()
    if wrapper:
        try:
            r = subprocess.run(shlex.split(wrapper) + ["ls", "-1", directory],
                               capture_output=True, text=True, timeout=25)
        except (OSError, subprocess.SubprocessError):
            return []
        if r.returncode != 0:
            return []
        return sorted(f.strip() for f in r.stdout.splitlines()
                      if f.strip().lower().endswith(".upf"))
    if not os.path.isdir(directory):
        return []
    return sorted(f for f in os.listdir(directory) if f.lower().endswith(".upf"))

def environment(settings=None):
    settings = settings or {}
    wrapper = (settings.get("wrapper") or "").strip()
    bins = find_binaries(settings)
    ver = probe_version(bins.get("pw.x"), wrapper=wrapper)
    return {
        "wrapper": wrapper,
        "binaries": bins,
        "version": ver,
        "mpirun": (settings.get("mpirun") or "").strip() or (mpirun() or ""),
        "cores": cores(),
        "memory_bytes": total_memory_bytes(),
        "wsl": is_wsl(),
        "pseudo_dirs": pseudo_dirs(),
        "cwd": os.getcwd(),
    }


def find_wsl_qe(distro=None):
    """Windows only: locate Quantum ESPRESSO inside WSL 2.

    Returns settings for pw/bands/dos/projwfc/mpirun plus the wrapper command
    that runs them, or None when WSL or QE is not there."""
    if os.name != "nt":
        return None
    def run(cmd, timeout=40):
        try:
            r = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout)
            return r.stdout if r.returncode == 0 else ""
        except (OSError, subprocess.SubprocessError):
            return ""
    if not distro:
        out = run(["wsl.exe", "-l", "-q"])
        names = [x.strip().replace("\x00", "") for x in out.splitlines() if x.strip()]
        if not names:
            return None
        distro = names[0]
    script = ("for b in pw.x bands.x dos.x projwfc.x; do "
              "printf '%s=%s\\n' \"$b\" \"$(command -v $b)\"; done; "
              "printf 'mpirun=%s\\n' \"$(command -v mpirun || command -v mpiexec)\"; "
              "for d in /usr/share/espresso/pseudo \"$HOME/q-e/pseudo\" \"$HOME/espresso/pseudo\"; do "
              "if ls \"$d\"/*.upf >/dev/null 2>&1; then printf 'pseudo_dir=%s\\n' \"$d\"; break; fi; done")
    out = run(["wsl.exe", "-d", distro, "--", "bash", "-lc", script])
    found = {}
    for line in out.splitlines():
        if "=" not in line:
            continue
        k, v = line.split("=", 1)
        found[k.strip()] = v.strip()
    if not found.get("pw.x"):
        return None
    return {"wrapper": "wsl.exe -d %s --" % distro,
            "pw": found.get("pw.x", ""), "bands": found.get("bands.x", ""),
            "dos": found.get("dos.x", ""), "projwfc": found.get("projwfc.x", ""),
            "mpirun": found.get("mpirun", ""), "pseudo_dir": found.get("pseudo_dir", "")}
