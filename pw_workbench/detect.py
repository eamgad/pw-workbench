"""Finding Quantum ESPRESSO on this machine, and asking it what it is."""
from __future__ import annotations
import glob, os, re, shlex, shutil, subprocess

# The names the rest of the app uses, and the file each one is on this platform.
CANON = ("pw.x", "bands.x", "dos.x", "projwfc.x")


def exe_suffix():
    return ".exe" if os.name == "nt" else ".x"


def exe_filename(canon, suffix=None):
    """'pw.x' -> 'pw.exe' on Windows, 'pw.x' everywhere else."""
    s = exe_suffix() if suffix is None else suffix
    return canon.split(".")[0] + s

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
    dirs = []
    if os.name == "nt":
        # a Windows Quantum ESPRESSO unpacked into Program Files, LocalAppData
        # or the home folder, with its executables in <root>\bin
        bases = [os.environ.get("ProgramFiles"), os.environ.get("ProgramFiles(x86)"),
                 os.environ.get("LOCALAPPDATA"), home]
        for base in bases:
            if not base:
                continue
            for pattern in ("*uantum*", "q-e*", "qe-*", "espresso*", "QE*"):
                for root in sorted(glob.glob(os.path.join(base, pattern))):
                    dirs += [os.path.join(root, "bin"), root]
        dirs += [os.path.join(home, "q-e", "bin"), os.path.join(home, "q-e")]
    dirs += [os.path.join(home, "q-e", "bin")]
    dirs += sorted(glob.glob(os.path.join(home, "q-e*", "bin")))
    dirs += sorted(glob.glob(os.path.join(home, "espresso*", "bin")))
    if os.name != "nt":
        dirs += ["/usr/local/bin", "/opt/bin"]
    seen, out = set(), []
    for d in dirs:
        if d and d not in seen:
            seen.add(d); out.append(d)
    return out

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
    for key, name in (("pw", "pw.x"), ("bands", "bands.x"), ("dos", "dos.x"), ("projwfc", "projwfc.x")):
        chosen = (settings.get(key) or "").strip()
        if chosen and os.path.isfile(chosen):
            found[name] = chosen
    # siblings of an explicitly chosen binary come from the same directory
    extra = []
    for key in ("pw","bands","dos","projwfc","mpirun"):
        v = (settings.get(key) or "").strip()
        if v and os.path.dirname(v) and os.path.dirname(v) not in extra:
            extra.append(os.path.dirname(v))
    for name in CANON:
        if found.get(name):
            continue
        filename = exe_filename(name)
        for r in extra + search_order():
            cand = os.path.join(r, filename)
            if os.path.isfile(cand):
                found[name] = cand; break
        if not found.get(name):
            found[name] = shutil.which(filename)
    return found


def scan_folder(directory, suffix=None):
    """Take every program from a folder the user pointed at.

    A Windows Quantum ESPRESSO unpacks to <root>\bin\pw.exe beside its runtime
    DLLs and often its own mpiexec, so the folder itself and its bin/ are both
    searched, one level of subfolders included."""
    out = {}
    if not directory or not os.path.isdir(directory):
        return out
    dirs = [directory]
    for sub in ("bin", "Bin", "BIN"):
        dirs.append(os.path.join(directory, sub))
    dirs += sorted(glob.glob(os.path.join(directory, "*", "bin")))
    for canon in CANON:
        filename = exe_filename(canon, suffix)
        for d in dirs:
            cand = os.path.join(d, filename)
            if os.path.isfile(cand):
                out[canon] = cand
                break
    names = (["mpiexec.exe", "mpirun.exe", "mpiexec", "mpirun"] if os.name == "nt"
             else ["mpiexec", "mpirun", "mpiexec.exe", "mpirun.exe"])
    for name in names:
        for d in dirs:
            cand = os.path.join(d, name)
            if os.path.isfile(cand):
                out.setdefault("mpirun", cand)
                break
    for sub in ("pseudo", "pseudos", "Pseudo", "PP"):
        d = os.path.join(directory, sub)
        if os.path.isdir(d) and list_pseudos(d):
            out["pseudo_dir"] = d
            break
    return out

VERSION_RE = re.compile(r"Program\s+\w+\s+v\.([0-9][^\s]*)", re.I)

CREATE_NO_WINDOW = 0x08000000


def quiet_kwargs():
    """Keep a console window from flashing up for every child on Windows."""
    return {"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {}


def probe_version(binary, timeout=25, wrapper=""):
    """Run the binary with empty input and read its banner."""
    if not binary: return None
    cmd = shlex.split(wrapper) + [binary] if (wrapper or "").strip() else [binary]
    try:
        r = subprocess.run(cmd, input="", capture_output=True, text=True, timeout=timeout,
                           **quiet_kwargs())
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

def physical_cores():
    """Real cores, not hyperthreads, where the platform will say so."""
    logical = cores()
    try:
        if os.name != "nt":
            ids = set()
            with open("/proc/cpuinfo", encoding="utf-8", errors="replace") as fh:
                physical = core = None
                for line in fh:
                    if line.startswith("physical id"):
                        physical = line.split(":")[1].strip()
                    elif line.startswith("core id"):
                        core = line.split(":")[1].strip()
                    elif not line.strip():
                        if physical is not None and core is not None:
                            ids.add((physical, core))
                        physical = core = None
                if physical is not None and core is not None:
                    ids.add((physical, core))
            if ids:
                return len(ids)
    except OSError:
        pass
    return logical


def total_memory_bytes():
    """Physical memory, on either platform, without a third-party module."""
    if os.name == "nt":
        try:
            import ctypes

            class _MemoryStatus(ctypes.Structure):
                _fields_ = [("dwLength", ctypes.c_ulong),
                            ("dwMemoryLoad", ctypes.c_ulong),
                            ("ullTotalPhys", ctypes.c_ulonglong),
                            ("ullAvailPhys", ctypes.c_ulonglong),
                            ("ullTotalPageFile", ctypes.c_ulonglong),
                            ("ullAvailPageFile", ctypes.c_ulonglong),
                            ("ullTotalVirtual", ctypes.c_ulonglong),
                            ("ullAvailVirtual", ctypes.c_ulonglong),
                            ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
            status = _MemoryStatus()
            status.dwLength = ctypes.sizeof(_MemoryStatus)
            if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status)):
                return int(status.ullTotalPhys)
        except Exception:
            pass
        return 0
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
    for d in search_order():
        cands.append(os.path.join(d, "pseudo"))
        cands.append(os.path.join(os.path.dirname(d), "pseudo"))
    out, seen = [], set()
    for c in cands:
        if c and c not in seen and os.path.isdir(c):
            seen.add(c); out.append(c)
    return out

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

def match_pseudo(element, files):
    """Si -> Si.pz-vbc.UPF, from whatever .upf names a folder holds.

    The Quantum ESPRESSO library ships .UPF in upper case and a file may be
    named si.* or Si-*, so nothing here depends on the case."""
    el = element.lower()
    cands = []
    for f in files:
        low = f.lower()
        if low.split(".")[0] == el or low.startswith(el + ".") or low.startswith(el + "-"):
            cands.append(f)
    pbe = [f for f in cands if "pbe" in f.lower()]
    return (pbe or cands or [None])[0]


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
        "physical_cores": physical_cores(),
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
