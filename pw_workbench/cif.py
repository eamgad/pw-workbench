"""CIF files: the cell and the atoms out of a crystallographic information file.

A CIF can list every atom in the cell, or only the symmetry-unique sites plus
the operations that generate the rest. Both are read here without asking which
one it is: the operations are applied to whatever sites the file lists, and
atoms that land on top of each other are merged. A file that lists every atom
in P 1 therefore comes back unchanged, and a file with one site and 192
operations comes back with eight.

Nothing is guessed. A file that names a space group but carries no operations
is refused with the space group named, because expanding from a number needs
the space-group tables and this build does not carry them.
"""
from __future__ import annotations
import os
import re

from .structure import MASS, bravais, cell_from_abc, cell_volume

TOL_ANGSTROM = 0.05        # two images closer than this are the same atom

SPACE_TAGS = ("_symmetry_space_group_name_h-m", "_space_group_name_h-m_alt",
              "_symmetry_space_group_name_h-m_alt", "_space_group_name_h-m")
NUMBER_TAGS = ("_symmetry_int_tables_number", "_space_group_it_number")
OP_TAGS = ("_symmetry_equiv_pos_as_xyz", "_space_group_symop_operation_xyz")


# ---------------------------------------------------------------- tokenizer
def tokens(text):
    """CIF tokens, with quotes, comments and the semicolon text blocks handled."""
    lines = text.splitlines()
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith(";"):
            block = [line[1:]]
            i += 1
            while i < len(lines) and not lines[i].startswith(";"):
                block.append(lines[i])
                i += 1
            i += 1
            yield "\n".join(block)
            continue
        j = 0
        while j < len(line):
            ch = line[j]
            if ch in " \t":
                j += 1
                continue
            if ch == "#":
                break
            if ch in "'\"":
                quote, j, buf = ch, j + 1, []
                while True:
                    if j >= len(line):
                        i += 1
                        if i >= len(lines):
                            break
                        line = lines[i]
                        j = 0
                        buf.append(" ")
                        continue
                    if line[j] == quote:
                        j += 1
                        break
                    buf.append(line[j])
                    j += 1
                yield "".join(buf)
                continue
            k = j
            while k < len(line) and line[k] not in " \t":
                k += 1
            yield line[j:k]
            j = k
        i += 1


def number(tok, default=None):
    """A CIF number: 3.3136, 3.3136(4), 1/3, ? or ."""
    if tok is None:
        return default
    t = str(tok).strip()
    if t in ("", ".", "?"):
        return default
    t = re.sub(r"\(\s*\d+\s*\)$", "", t)          # the uncertainty, 3.3136(4)
    try:
        if "/" in t:
            num, den = t.split("/", 1)
            return float(num) / float(den)
        return float(t.replace("D", "E").replace("d", "e"))
    except (ValueError, ZeroDivisionError):
        return default


def _is_tag(tok):
    low = tok.lower()
    return tok.startswith("_") or low.startswith(("loop_", "data_", "stop_", "save_"))


def read_blocks(text):
    """{tag: value} and the loops, from every data block in the file."""
    toks = list(tokens(text))
    items, loops, blocks = {}, [], []
    i = 0
    while i < len(toks):
        tok = toks[i]
        low = tok.lower()
        if low.startswith("data_"):
            blocks.append(tok[5:])
            i += 1
            continue
        if low == "loop_":
            i += 1
            tags = []
            while i < len(toks) and toks[i].startswith("_"):
                tags.append(toks[i].lower())
                i += 1
            values = []
            while i < len(toks) and not _is_tag(toks[i]):
                values.append(toks[i])
                i += 1
            width = len(tags) or 1
            rows = [values[k:k + width] for k in range(0, len(values), width)]
            loops.append((tags, [r for r in rows if len(r) == width]))
            continue
        if tok.startswith("_"):
            tag = low
            i += 1
            if i < len(toks) and not _is_tag(toks[i]):
                items[tag] = toks[i]
                i += 1
            else:
                items[tag] = ""
            continue
        i += 1
    return items, loops, blocks


# ---------------------------------------------------------------- symmetry
def parse_operation(text):
    """'x+1/2, -y, z-1/4' as a rotation and a shift, in crystal coordinates."""
    parts = [p.strip().lower().replace(" ", "") for p in str(text).split(",")]
    if len(parts) != 3:
        raise ValueError("a symmetry operation needs three parts: %r" % text)
    rows, shifts = [], []
    for part in parts:
        row = [0.0, 0.0, 0.0]
        shift = 0.0
        for tok in re.findall(r"[+-]?[^+-]+", part):
            sign = -1.0 if tok.startswith("-") else 1.0
            body = tok.lstrip("+-")
            if not body:
                continue
            axes = [ch for ch in body if ch in "xyz"]
            if axes:
                for axis in axes:
                    coef = body.replace(axis, "").rstrip("*")
                    row["xyz".index(axis)] += sign * (number(coef, 1.0) if coef else 1.0)
            else:
                shift += sign * number(body, 0.0)
        rows.append(row)
        shifts.append(shift)
    return rows, shifts


def _apply(op, frac):
    rows, shifts = op
    return [(sum(rows[i][j] * frac[j] for j in range(3)) + shifts[i]) % 1.0 for i in range(3)]


# ---------------------------------------------------------------- reading
def _element(label, kind):
    """The element, from _atom_site_type_symbol when it is there, else the label.

    Labels are P1, P2, O1, Si3 and so on: atom 1 of phosphorus, not element P1."""
    for text in (kind, label):
        if not text:
            continue
        m = re.match(r"\s*([A-Za-z]{1,2})", str(text))
        if not m:
            continue
        raw = m.group(1)
        for candidate in (raw[0].upper() + raw[1:].lower(), raw[0].upper()):
            if candidate in MASS:
                return candidate
    return None


def parse_cif(text, path=""):
    """The structure a CIF describes, plus a plain account of what was done."""
    items, loops, blocks = read_blocks(text)

    if len(blocks) > 1:
        raise ValueError("this file holds %d data blocks (%s); open the one you want "
                         "in a text editor and save it on its own"
                         % (len(blocks), ", ".join(blocks)))

    # --- the cell
    lengths = [number(items.get("_cell_length_" + ax)) for ax in "abc"]
    if not all(lengths):
        raise ValueError("this CIF has no cell: it gives no _cell_length_a, _b, _c. "
                         "Nothing here can be used without one.")
    angles = [number(items.get("_cell_angle_" + ax), None) for ax in ("alpha", "beta", "gamma")]
    missing_angles = sum(1 for a in angles if a is None)
    angles = [90.0 if a is None else a for a in angles]
    cell = cell_from_abc(lengths[0], lengths[1], lengths[2], *angles)

    # --- the symmetry operations
    op_loops = [lp for lp in loops if any(t in OP_TAGS for t in lp[0])]
    if len(op_loops) > 1:
        raise ValueError("this file has %d symmetry blocks; it should have one. "
                         "Save the block you want on its own." % len(op_loops))
    name = ""
    for tag in SPACE_TAGS:
        if items.get(tag):
            name = items[tag]
            break
    number_tag = next((items[t] for t in NUMBER_TAGS if items.get(t)), "")
    ops, op_source = [], ""
    if op_loops:
        tags, rows = op_loops[0]
        col = next(i for i, t in enumerate(tags) if t in OP_TAGS)
        for row in rows:
            try:
                ops.append(parse_operation(row[col]))
            except ValueError:
                continue
        op_source = "operations in the file"
    if not ops:
        plain = name.replace(" ", "").upper()
        if plain in ("P1", "") and str(number_tag).strip() in ("", "1"):
            ops = [parse_operation("x,y,z")]
            op_source = "P 1, so no expansion"
        else:
            raise ValueError(
                "this CIF names the space group %s but carries no symmetry operations, "
                "so the atoms cannot be expanded. Expanding from the number alone needs "
                "the space-group tables, which this build does not carry. Ask for the CIF "
                "with its _symmetry_equiv_pos_as_xyz loop, or export it in P 1."
                % (name or ("No. %s" % number_tag if number_tag else "unknown")))

    # --- the atom sites
    site_loops = [lp for lp in loops if "_atom_site_fract_x" in lp[0]]
    if not site_loops:
        raise ValueError("this CIF lists no atom positions: there is no "
                         "_atom_site_fract_x loop to read.")
    if len(site_loops) > 1:
        raise ValueError("this file has %d atom-site loops; it should have one." % len(site_loops))
    tags, rows = site_loops[0]
    col = {t: i for i, t in enumerate(tags)}

    def get(row, tag):
        i = col.get(tag)
        return row[i] if i is not None and i < len(row) else None

    sites, partial, unknown = [], [], []
    for row in rows:
        fx, fy, fz = (number(get(row, "_atom_site_fract_" + a)) for a in "xyz")
        if fx is None or fy is None or fz is None:
            continue
        label = get(row, "_atom_site_label")
        kind = get(row, "_atom_site_type_symbol")
        element = _element(label, kind)
        if element is None:
            unknown.append(str(kind or label))
            continue
        occ = number(get(row, "_atom_site_occupancy"), 1.0)
        if occ is not None and occ < 0.999:
            partial.append((label or element, occ))
        sites.append((element, fx, fy, fz))
    if not sites:
        raise ValueError("this CIF lists %d atom sites and none of them could be read: %s"
                         % (len(rows), ", ".join(sorted(set(unknown))) or "no coordinates"))
    if unknown:
        raise ValueError("this CIF uses element symbols this app does not know: %s"
                         % ", ".join(sorted(set(unknown))))

    # --- expand, then merge the atoms that land on top of each other
    atoms, removed = [], 0
    for element, fx, fy, fz in sites:
        for op in ops:
            p = _apply(op, (fx, fy, fz))
            if _same_atom(atoms, cell, element, p):
                removed += 1
                continue
            atoms.append((element, p[0], p[1], p[2]))

    report = _report(len(sites), len(ops), len(atoms), removed, name, number_tag,
                     lengths, angles, missing_angles, partial, op_source)
    return {"cell": cell, "atoms": atoms, "report": report, "path": path,
            "comment": "read from CIF", "lattice": bravais(cell),
            "volume": cell_volume(cell),
            "cif": {"space_group": name, "number": number_tag,
                    "unique_sites": len(sites), "operations": len(ops),
                    "duplicates_merged": removed, "partial": partial}}


def _same_atom(atoms, cell, element, frac):
    """Is this image already in the list? Compared in angstrom, wrapped into the cell."""
    for other in atoms:
        if other[0] != element:
            continue
        d = [frac[i] - other[i + 1] for i in range(3)]
        d = [x - round(x) for x in d]
        cart = [sum(cell[j][i] * d[j] for j in range(3)) for i in range(3)]
        if sum(c * c for c in cart) ** 0.5 < TOL_ANGSTROM:
            return True
    return False


def _report(sites, ops, atoms, removed, name, number_tag, lengths, angles,
            missing_angles, partial, op_source):
    """One plain sentence for the Structure panel."""
    if ops == 1 and removed == 0 and sites == atoms:
        how = "%s with every atom listed, so nothing was expanded" % (name.strip() or "P 1")
    elif ops == 1:
        how = "no symmetry operations to apply, %d duplicate images merged" % removed
    else:
        how = ("symmetry expanded from %d unique site%s with %d operation%s"
               % (sites, "" if sites == 1 else "s", ops, "" if ops == 1 else "s"))
        if removed:
            how += ", %d duplicate image%s merged" % (removed, "" if removed == 1 else "s")
    text = "read from CIF: %d atoms, %s" % (atoms, how)
    if ops > 1:
        group = name.strip()
        if number_tag:
            group = "%s, No. %s" % (group, number_tag) if group else "No. %s" % number_tag
        if group:
            text += " (%s)" % group
    text += "; cell %.4f %.4f %.4f Å, %.1f %.1f %.1f°" % (lengths[0], lengths[1], lengths[2],
                                                          angles[0], angles[1], angles[2])
    if missing_angles:
        text += "; %d angle%s missing and taken as 90°" % (missing_angles,
                                                           "" if missing_angles == 1 else "s")
    if partial:
        values = ", ".join("%.2f" % occ for _label, occ in partial)
        text += ("; %d site%s have occupancy below 1 (%s) and %s kept as full atoms, "
                 "since a periodic SCF has no partial occupancy"
                 % (len(partial), "" if len(partial) == 1 else "s", values,
                    "it is" if len(partial) == 1 else "they are"))
    return text


def read_cif(path):
    with open(path, "r", encoding="utf-8", errors="replace") as fh:
        text = fh.read()
    return parse_cif(text, path)


def looks_like_cif(path):
    """By extension, or by the first thing the file says."""
    if os.path.splitext(path)[1].lower() in (".cif", ".mcif"):
        return True
    try:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            head = fh.read(400).lstrip()
    except OSError:
        return False
    return "_cell_length_" in head
