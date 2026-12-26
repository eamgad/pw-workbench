"""The three plots, drawn with matplotlib into whatever axes it is given."""
from __future__ import annotations

INK = "#2b5d8c"
PROJ = "#b06a3b"
GREY = "#8a8a86"
GRID = "#dcdcd8"


def _clean(ax):
    ax.grid(True, color=GRID, linewidth=0.7)
    for side in ("top", "right"):
        ax.spines[side].set_visible(False)
    ax.tick_params(labelsize=8)


def _empty(ax, text):
    ax.text(0.5, 0.5, text, ha="center", va="center", color="#666", transform=ax.transAxes)
    ax.set_axis_off()


def draw_bands(ax, bands, fermi, labels=None, label_idx=None):
    if not bands:
        _empty(ax, "no band data in this run")
        return
    xs = [p[0] for p in bands[0]]
    for b in bands:
        ax.plot([p[0] for p in b], [p[1] - fermi for p in b], color=INK, linewidth=1.0)
    ax.axhline(0.0, color=GREY, linewidth=0.9, linestyle=(0, (4, 3)))
    if labels and label_idx:
        ticks, texts = [], []
        for lab, i in zip(labels, label_idx):
            if 0 <= i < len(xs):
                ticks.append(xs[i]); texts.append(lab)
        if ticks:
            ax.set_xticks(ticks)
            ax.set_xticklabels(texts, fontsize=9)
            for t in ticks:
                ax.axvline(t, color=GRID, linewidth=0.7)
    ax.set_xlim(min(xs), max(xs))
    ax.set_ylabel("Energy - E$_F$ (eV)", fontsize=9)
    _clean(ax)


def draw_dos(ax, xs, ys, fermi, projected=None, title="total DOS"):
    if not xs:
        _empty(ax, "no DOS data in this run")
        return
    x = [v - fermi for v in xs]
    ax.plot(x, ys, color=INK, linewidth=1.4, label=title)
    if projected:
        ax.plot(x, projected, color=PROJ, linewidth=1.1, linestyle=(0, (4, 2)),
                label="sum over atoms and orbitals")
        ax.legend(frameon=False, fontsize=8, loc="upper right")
    ax.axvline(0.0, color=GREY, linewidth=0.9, linestyle=(0, (4, 3)))
    ax.set_xlabel("Energy - E$_F$ (eV)", fontsize=9)
    ax.set_ylabel("states/eV", fontsize=9)
    ax.set_xlim(min(x), max(x))
    _clean(ax)


def draw_conv(ax, cutoffs, energies):
    if not cutoffs or not energies:
        _empty(ax, "no convergence data in this run")
        return
    ref = energies[-1]
    dev = [(e - ref) * 1000.0 for e in energies]
    ax.plot(cutoffs, dev, color=INK, linewidth=1.2, marker="o", markersize=4)
    ax.axhline(0.0, color=GREY, linewidth=0.9, linestyle=(0, (4, 3)))
    ax.set_xlabel("ecutwfc (Ry)", fontsize=9)
    ax.set_ylabel("E - E(highest cutoff), meV", fontsize=9)
    ax.set_xticks(list(cutoffs))
    _clean(ax)
