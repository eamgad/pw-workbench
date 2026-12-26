"""Running a chain of steps in one folder, and streaming what they print."""
from __future__ import annotations
import datetime, os, shlex, subprocess, threading, time

CREATE_NO_WINDOW = 0x08000000

class Run:
    def __init__(self, root, steps, env):
        self.root = root
        self.steps = steps
        self.env = env
        self.status = "ready"        # ready | running | done | failed | stopped
        self.current = None
        self.log_path = os.path.join(root, "log.txt")
        self.proc = None
        self.stop_flag = False
        self.results = {}
        self.step_started = None
        self.started = None
        self.finished = None

    def log(self, text):
        """One line in the run's log, flushed at once so the window sees it."""
        try:
            with open(self.log_path, "a", encoding="utf-8", buffering=1) as fh:
                fh.write(text.rstrip("\n") + "\n")
                fh.flush()
        except OSError:
            pass

    def command(self, exe):
        path = self.env["binaries"].get(exe) or exe
        mpirun = self.env.get("mpirun")
        np_ = self.env.get("np") or 1
        cmd = [mpirun, "-np", str(np_), path] if (mpirun and np_ > 1) else [path]
        wrapper = (self.env.get("wrapper") or "").strip()
        if wrapper:
            cmd = shlex.split(wrapper) + cmd
        return cmd

    def start(self):
        self.status = "running"
        self.started = datetime.datetime.now()
        t = threading.Thread(target=self._run, daemon=True)
        t.start()

    def _run(self):
        try:
            for step in self.steps:
                if self.stop_flag:
                    self.status = "stopped"; self.log("stopped by the user"); return
                self.current = step["name"]
                self.step_started = datetime.datetime.now()
                inp = os.path.join(self.root, step["name"] + ".in")
                out = os.path.join(self.root, step["name"] + ".out")
                with open(inp, "w", encoding="utf-8") as fh:
                    fh.write(step["input"])
                self.log("== %s  (%s)" % (step["name"], step["exe"]))
                cmd = self.command(step["exe"])
                self.log("$ " + " ".join(cmd))
                child_env = dict(os.environ)
                # Intel and gfortran both hold a pipe buffer unless told not to;
                # without this the output arrives in 4 KB bursts or not at all
                child_env["FORT_BUFFERED"] = "false"
                child_env.setdefault("GFORTRAN_UNBUFFERED_ALL", "y")
                extra = {"creationflags": CREATE_NO_WINDOW} if os.name == "nt" else {}
                with open(inp, encoding="utf-8") as fin, \
                        open(out, "w", encoding="utf-8", buffering=1) as fout:
                    self.proc = subprocess.Popen(
                        cmd, cwd=self.root, stdin=fin, stdout=subprocess.PIPE,
                        stderr=subprocess.STDOUT, text=True, bufsize=1,
                        env=child_env, **extra)
                    # read the child's output as it arrives, keeping the .out file
                    # whole and echoing each line into the log the window watches
                    for line in iter(self.proc.stdout.readline, ""):
                        fout.write(line)
                        fout.flush()
                        self.log(line.rstrip("\n"))
                    self.proc.stdout.close()
                    self.proc.wait()
                code = self.proc.returncode
                self.log("%s exited with %d" % (step["name"], code))
                self.results[step["name"]] = {"exit": code, "out": out}
                text = open(out, encoding="utf-8", errors="replace").read()
                if "JOB DONE" not in text and step["exe"] not in ("bands.x", "dos.x"):
                    self.status = "failed"
                    self.log("stopped: %s did not reach JOB DONE" % step["name"])
                    return
            self.status = "done"
        except Exception as exc:
            self.status = "failed"
            self.log("runner error: %r" % (exc,))
        finally:
            self.finished = datetime.datetime.now()

    def stop(self):
        self.stop_flag = True
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()

def new_run_dir(root):
    stamp = datetime.datetime.now().strftime("%Y-%m-%d_%H%M_%S")
    path = os.path.join(root, stamp)
    os.makedirs(path, exist_ok=False)
    return path
