"""One report file: the header, the summary, and every output whole."""
from __future__ import annotations
import datetime, os

def write(path, header, summary_rows, outputs):
    lines = ["PW Workbench report", "===================", ""]
    for k, v in header:
        lines.append("%-22s %s" % (k, v))
    lines += ["", "Summary, as the window shows it", "-------------------------------"]
    for row in summary_rows:
        lines.append(row)
    for name, text in outputs:
        lines += ["", "===== %s =====" % name, text]
    with open(path, "w", encoding="utf-8") as fh:
        fh.write("\n".join(lines) + "\n")
    return path
