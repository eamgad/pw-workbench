# PW Workbench 0.2.8

A window on Quantum ESPRESSO for crystalline solids. Six jobs: SCF, Relax, Bands,
DOS, PDOS, and a convergence study of the total energy against the cutoff. Each
job writes the Quantum ESPRESSO input files it is, runs them in a folder of its
own, reads the numbers back, and keeps a report you can send to someone.

GPL-2.0, the same licence as Quantum ESPRESSO.

## Install on Ubuntu, or in WSL 2 on Windows

    git clone https://github.com/eamgad/pw-workbench.git
    cd pw-workbench
    ./setup.sh
    ./pw-workbench

`setup.sh` makes a private Python environment at `~/.local/share/pw-workbench/venv`
and installs PySide6 and matplotlib into it. Nothing goes into the system Python,
which Ubuntu 24.04 refuses by design (PEP 668), so there is no
`--break-system-packages` and no "externally managed environment" error to get
past. If `python3-venv` is missing, the script says so and the fix is one line:
`sudo apt install python3-venv`.

`./pw-workbench` starts the window. In WSL 2 on Windows 11 it opens on the
Windows desktop; on a machine with no display it says so and stops.

A first run: press **Use the silicon example**, check the cutoffs and the k-grid,
press **Run**. It writes `~/pw-workbench/runs/<date>_<time>/` and fills in the
Summary and Plot tabs.

## Install on Windows

Download `PW-Workbench.exe` from
[Releases](https://github.com/eamgad/pw-workbench/releases). No Python, no Qt, no
installer. It is built by PyInstaller on a version tag, from this repository.

Quantum ESPRESSO is the real prerequisite, and on Windows that usually means
WSL 2:

1. Install Ubuntu in WSL 2 and install Quantum ESPRESSO inside it, so `pw.x` runs
   in a WSL terminal.
2. In the app, open **Programs and folders** and press **Find in WSL**. It lists
   your WSL distributions, looks for `pw.x`, `bands.x`, `dos.x`, `projwfc.x`,
   `mpirun` and a pseudopotential folder inside the first one, and fills every
   field, including **Launch through** = `wsl.exe -d Ubuntu --`.
3. Run as usual. Every command then runs inside WSL, and the pseudopotential
   folder is read there too, so paths are the Linux ones
   (`/usr/share/espresso/pseudo`, `~/q-e/pseudo`).

A native Windows Quantum ESPRESSO works too, without WSL. Unpack it, then in the
app open **Programs and folders** and press **Find in a folder…**, pointing at the
folder you unpacked: it takes `bin\pw.exe`, `bin\bands.exe`, `bin\dos.exe`,
`bin\projwfc.exe`, the `mpiexec` that came with it and a `pseudo` folder if there
is one, then reads the version out of the binary. On Windows the programs are
`pw.exe` and friends, not `pw.x`; the app looks for the right name on each
platform and shows the one it chose in the header.

By hand it is the same thing: set **Launch through** to `wsl.exe -d <distro> --`
and the program paths to the Linux paths inside that distribution. Run folders
stay on the Windows side; WSL starts in that folder, so the inputs' relative
`outdir` works unchanged. Two limits worth knowing: the memory estimate compares
against the Windows machine's memory rather than the WSL VM's (WSL takes half by
default), and **Stop** ends the `wsl.exe` process, so check with `ps` inside WSL
that `pw.x` went with it.

## What you need

- **Quantum ESPRESSO.** `pw.x` for every job; `bands.x` for Bands, `dos.x` for
  DOS, `projwfc.x` for PDOS. 6.7 or newer; the inputs it writes are 7.x shapes.
- **Linux:** Python 3.9 or newer. The setup script brings Qt and matplotlib.
- **Windows:** nothing but the exe, plus Quantum ESPRESSO itself, either native
  or inside WSL 2.

## The window

Left: the structure, the calculation, and (collapsed) the programs and folders.
Right: five tabs.

- **Input** shows every file exactly as it will be written, one per step.
- **View** is the crystal itself: atoms as spheres, coloured by element and sized
  by covalent radius, inside the cell drawn from the three lattice vectors, so a
  hexagonal or monoclinic cell draws as itself and not as a box. Drag to rotate,
  wheel to zoom, **R** or **Reset view** to go back, **Save PNG** writes the
  picture at the angle and size you are looking at. The drawing fills the tab and
  follows the window as you resize or maximise it. **Periodic images** repeats the
  cell into its 26 neighbours, dimmed and off by default. **Background** sets the
  colour behind the cell — white, light grey, dark, or any colour you pick — and
  the cell edges, the axis labels and the legend take their colour from it, so it
  stays readable on all of them. The choice is remembered between sessions. It is
  drawn with Qt's own painter: no OpenGL, no extra package.
- **Output** is the run's log, streamed as it happens.
- **Summary** is the numbers read back out of the outputs: total energy in Ry and
  eV, per atom, SCF iterations, Fermi energy or the highest occupied and lowest
  unoccupied levels with the gap, forces, BFGS steps, k points, bands, plane
  waves, Quantum ESPRESSO's own RAM estimate, wall time, the spilling parameter,
  and for the convergence job a table of energy against cutoff.
- **Plot** is bands along the k-path with the Fermi level at zero, DOS or PDOS
  against energy, or the convergence curve. The toolbar saves the figure.

**Reduce to primitive cell**, in the Structure area, finds the smallest cell that
still describes the same crystal: a 2x2x2 supercell and the 8-atom cubic cell both
come down to the same 2 atoms. It shows what it did before it does it - atoms and
volume before and after, the tolerance it compared coordinates with, and the
integer matrix M with `old cell = M · new cell` - and the cell it replaces is kept,
with **Back to the original cell** to return to it. Your file is never touched. A
cell whose atoms are not an exact repeat comes back unchanged, with a message
saying no reduction was found, rather than an invented symmetry.

**Make a supercell…** repeats the cell n1 × n2 × n3 times, and says what that does
before it does it: atoms, volume and the k-grid it will use. A substitution needs a
big cell to be dilute at all — one atom in a 2×2×2 supercell of the cubic cell is
1.6 % — and the k-grid falls from 7 7 7 to 2 2 2 on its own.

**Substitute an atom…** puts another element on one site, leaving the cell and the
site where they are. It tells you what that does to the electron count: replacing
silicon with phosphorus adds one valence electron, so `tot_charge = +1` keeps the
cell's electron count at the host's and Quantum ESPRESSO adds the compensating
background; untick the box to keep the extra electron and the cell neutral. What
comes out is the total energy of that cell — a formation energy needs the host and
the pure element calculated the same way plus a charge correction, and this app
does not do that.

**Ctrl+F** opens a find bar on whichever text pane has the focus — Input,
Output or Summary. It searches as you type, Enter and Shift+Enter step forward
and back through the matches, the bar counts them ("3 of 17", or "no matches"),
the current match is marked in the text and scrolled to, and Esc closes it and
puts the caret back where it was. It keeps working while a run is still writing:
new lines do not move the match you are on and do not take the focus out of the
search field.

**Help → About**, or the About button in the header, shows the version, the
licence, the Quantum ESPRESSO it is running against and the source link.

The header always shows the Quantum ESPRESSO version and **the exact `pw.x` that
will run**, so a second QE build on the same machine cannot be picked silently.
Each run folder also holds `versions.txt`: the app version, the job, the
structure, the Python and system, the QE version, all five program paths, the
launch-through line, the cores and the pseudopotentials used.

## Where the programs come from

An explicit path wins. Open **Programs and folders** to see and change all five
programs, the pseudopotential folder, the run folder and the launch-through
command; the chosen `pw.x` is repeated in the header. **Detect again** forgets
those paths and searches `~/q-e/bin`, `~/q-e*/bin`, `~/espresso*/bin`, `PATH`,
`/usr/local/bin`, `/usr/bin`, `/opt/bin`, in that order, and takes the siblings of
whatever it finds. PATH order alone is never trusted. Settings live in
`~/.config/pw-workbench/settings.json`.

## The jobs

| Job | Steps | What you get |
| --- | --- | --- |
| SCF | `pw.x` | total energy, SCF iterations, Fermi energy, forces |
| Relax | `pw.x` (relax) | BFGS steps, final energy, forces |
| VC-Relax | `pw.x` (vc-relax) | the relaxed cell, volume change, final stress, and whether the cell converged |
| Bands | `pw.x` scf, `pw.x` bands, `bands.x` | band plot along the path |
| DOS | `pw.x` scf, `pw.x` nscf, `dos.x` | DOS against energy |
| PDOS | `pw.x` scf, `pw.x` nscf, `projwfc.x` | total PDOS plus the sum over atoms and orbitals |
| Convergence | five SCF runs at 30, 40, 50, 60, 70 Ry | energy against cutoff in meV, and a table in the summary |

## vc-relax

**VC-Relax** relaxes the cell as well as the ions: `calculation = 'vc-relax'` with a
`&CELL` namelist (`cell_dynamics = 'bfgs'`, `press` in kbar, and `cell_dofree` for
which degrees of freedom may move — all, ibrav, xyz or 2D) and `ion_dynamics =
'bfgs'` in `&IONS`. The two controls appear in the Calculation area only for this
job. The cell is written out as `CELL_PARAMETERS`, so a cell that is not
ibrav-fixed relaxes as itself.

The Summary then reports what a vc-relax is for: the relaxed a, b and c in Å and
the three angles in degrees, the volume before and after with the percentage, the
final stress tensor and pressure, and the energy. If the run did not converge the
cell it says so plainly rather than showing the last cell as if it were the
answer.

**Use the relaxed cell** puts the relaxed geometry into Structure, so the next job
runs on it; **Save the relaxed cell…** writes it as an xyz file with its `Lattice`
line, which the app reads back like any other structure. Both leave the file you
loaded alone, and **Back to the original cell** returns to it.

## Reducing to the primitive cell

No symmetry library is involved, and none is needed for this question. The app
asks the crystal's own atom list which translations leave it unchanged: for every
atom of the same element it tries the shift to every other atom, and keeps the
shifts under which every atom lands on an atom of its own element. Those shifts
form a group, its order is the number of primitive cells inside the loaded cell,
and the primitive lattice is the lattice generated by the cell's own vectors plus
those shifts - put on a common denominator, reduced to a basis by integer row
operations, then described by its shortest, most even-angled basis so the result
is still recognisable (the 8-atom cubic cell comes back as the 60° rhombohedral
primitive cell of the fcc lattice, not as an unclassifiable shape).

The integer matrix is the check: `old cell = M · new cell`, so its determinant is
the number of old cells in one new one - 4 for the cubic silicon cell, 8 for a
2x2x2 supercell, 27 for 3x3x3. Coordinates are compared with a tolerance of 1e-3
in fractional units (0.005 Å on a 5 Å cell), which is the number the dialog shows.
A tighter tolerance refuses a structure whose atoms have been rounded, and a cell
that is genuinely distorted is refused rather than reduced.

## Doping

A substitution is not a new kind of calculation, it is the same one on a cell whose
atom list has one element changed. The lattice, the site and the fractional
coordinates stay exactly as they were; only the species at that site moves. The
file is never written to, and **Back to the original cell** is always there.

Two things change underneath, and both are shown rather than left to be discovered:

- **The k-grid.** A 64-atom supercell is 10.86 Å across, and 2×2×2 Gamma-centred
  is what it wants; the 7 7 7 of the cubic cell would be 343 points of wasted time.
  The grid follows the cell, and the dialog says what it will be.
- **The electron count.** Phosphorus has five valence electrons where silicon has
  four. Keeping the cell's electron count at the host's means `tot_charge = +1`,
  which makes the cell charged, and Quantum ESPRESSO then adds the compensating
  jellium background on its own. The card is written for you, with a comment line
  above `&CONTROL` saying why, in the file itself.

The number a run then produces is the total energy of that cell. It is not a
formation energy: that needs the host cell and the pure element computed the same
way, and a charged cell needs a correction on top. The dialog says so.

## The View tab

The cell is not assumed to be a box. The eight corners are built from the three
lattice vectors as `i·a + j·b + k·c`, then rotated and projected
orthographically, so whatever the input file says about the cell is what you see:
a 60° rhombohedral primitive cell for fcc silicon, a 120° cell for wurtzite, a
skewed one for monoclinic. Atoms are placed at `x·a + y·b + z·c` from their
fractional coordinates, which is why the app converts every structure to
fractional coordinates once, on loading, whatever the file held.

Radii are covalent radii scaled down to a third, so elements differ in size
without neighbours swallowing each other. Colours are Jmol's, the palette most
people already read without a key, and the legend counts the atoms of the cell.
An atom written just outside the cell is drawn inside it, the way Quantum
ESPRESSO reads it; the file and the input are untouched.

On a dark background the same element colours are used, but any colour too close
to the background's brightness is moved until it stands out: hydrogen is almost
white and nitrogen almost black in Jmol's palette, so one or the other would
vanish if the palette were used raw. The hue stays, only the lightness moves.

**Save PNG** renders the same picture at the screen's own device pixel ratio, so
the file is sharp on a HiDPI screen and identical to what is on screen, at
whatever window size it is.

## Defaults, and why

| Setting | Default | Why |
| --- | --- | --- |
| Cutoffs | 40 / 320 Ry, or the pseudopotential's own suggestion | Read from the UPF header when it states one; 8x ecutwfc for ultrasoft and PAW sets |
| k-grid | round(40 A / cell edge), at least 1 | A 5 A cell gets a 7x7x7 grid, a 25 A cell gets 2x2x2 |
| Dense grid (bands, DOS, PDOS) | twice the SCF grid, at most 24 | The non-self-consistent steps want the denser mesh |
| Bands | valence/2 + 4 | Enough to see the bottom of the conduction band |
| conv_thr | 1e-8 | Later steps inherit the density, so tighter than the 1e-6 default |
| etot / force thresholds | 1e-5 / 1e-4 | Both must be met; the QE defaults are loose |
| Cores | min(14, available) | 14 on a 16-core machine leaves room for the desktop |
| k-path | the standard path for cubic, tetragonal, hexagonal, orthorhombic or monoclinic cells | Five lattices, the conventional labels |
| Convergence cutoffs | 30 to 70 Ry in five steps, ecutrho held at the same ratio | The range where a norm-conserving set is settled and an ultrasoft one is close |

## Runs and reports

Every run gets its own folder under `~/pw-workbench/runs/`: `01_scf.in`,
`01_scf.out`, then the next step, `log.txt` and `versions.txt`. **Save report**
writes one text file with the settings, the summary and every output file whole.

## What this version does not do

- Structures come from an `.xyz` that carries a cell (ASE extxyz `Lattice=`
  line). Coordinates in the file are cartesian and are converted to fractional.
  There is no structure editor and no 3D view.
- No symmetry analysis; the k-path comes from the Bravais lattice of the cell,
  for five lattices.
- A finished run cannot be restarted from where it stopped.
- The parsers are checked against saved outputs in `tests/fixtures/`, written to
  the documented 7.x format. A real run from your machine is the better test;
  if something reads wrong, the run folder has everything needed to fix it.

## Tests

    python3 tests/test_parse.py
    python3 tests/test_summary.py

Neither needs Qt or a display.

## Licence

GPL-2.0. See `LICENSE`.
