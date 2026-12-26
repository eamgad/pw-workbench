"""The crystal, drawn by hand: no OpenGL, no plotting library, no dependency.

Orthographic projection of the cell and its atoms, rotated by dragging, scaled
by the wheel, painted with QPainter so it is crisp at any device pixel ratio.
The cell comes from the three lattice vectors, so a hexagonal or monoclinic
cell draws as itself rather than as a box.
"""
from __future__ import annotations

import math

from PySide6.QtCore import Qt, QPointF, QRectF
from PySide6.QtGui import (QColor, QFont, QImage, QPainter, QPen, QRadialGradient)
from PySide6.QtWidgets import QWidget

# Jmol's element colours, which most people already read without a key.
COLOURS = {
    "H": "#ffffff", "He": "#d9ffff", "Li": "#cc80ff", "Be": "#c2ff00", "B": "#ffb5b5",
    "C": "#909090", "N": "#3050f8", "O": "#ff0d0d", "F": "#90e050", "Ne": "#b3e3f5",
    "Na": "#ab5cf2", "Mg": "#8aff00", "Al": "#bfa6a6", "Si": "#f0c8a0", "P": "#ff8000",
    "S": "#ffff30", "Cl": "#1ff01f", "Ar": "#80d1e3", "K": "#8f40d4", "Ca": "#3dff00",
    "Ti": "#bfc2c7", "V": "#a6a6ab", "Cr": "#8a99c7", "Mn": "#9c7ac7", "Fe": "#e06633",
    "Co": "#f090a0", "Ni": "#50d050", "Cu": "#c88033", "Zn": "#7d80b0", "Ga": "#c28f8f",
    "Ge": "#668f8f", "As": "#bd80e3", "Se": "#ffa100", "Br": "#a62929", "Mo": "#54b5b5",
    "Ag": "#c0c0c0", "Cd": "#ffd98f", "In": "#a67573", "Sn": "#668080", "Sb": "#9e63b5",
    "Te": "#d47a00", "I": "#940094", "Ba": "#00c900", "W": "#2194d6", "Pt": "#d0d0e0",
    "Au": "#ffd123", "Hg": "#b8b8d0", "Pb": "#575961", "Bi": "#9e4fb5",
}

# Covalent radii in angstrom, used only to make one element visibly larger than
# another; the drawing scales them down so neighbours stay apart.
RADII = {
    "H": 0.31, "He": 0.28, "Li": 1.28, "Be": 0.96, "B": 0.84, "C": 0.76, "N": 0.71,
    "O": 0.66, "F": 0.57, "Ne": 0.58, "Na": 1.66, "Mg": 1.41, "Al": 1.21, "Si": 1.11,
    "P": 1.07, "S": 1.05, "Cl": 1.02, "Ar": 1.06, "K": 2.03, "Ca": 1.76, "Ti": 1.60,
    "V": 1.53, "Cr": 1.39, "Mn": 1.39, "Fe": 1.32, "Co": 1.26, "Ni": 1.24, "Cu": 1.32,
    "Zn": 1.22, "Ga": 1.22, "Ge": 1.20, "As": 1.19, "Se": 1.20, "Br": 1.20, "Mo": 1.54,
    "Ag": 1.45, "Cd": 1.44, "In": 1.42, "Sn": 1.39, "Sb": 1.39, "Te": 1.38, "I": 1.39,
    "Ba": 2.15, "W": 1.62, "Pt": 1.36, "Au": 1.36, "Hg": 1.32, "Pb": 1.46, "Bi": 1.48,
}

MAX_IMAGES = 26
MAX_ATOMS_DRAWN = 1200


def colour_for(element):
    return QColor(COLOURS.get(element, "#b0a0c0"))


def radius_for(element):
    return RADII.get(element, 1.0)


class CrystalView(QWidget):
    """The structure in the cell, rotated by dragging and scaled by the wheel."""

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setMinimumSize(260, 220)
        self.setMouseTracking(True)
        self.setFocusPolicy(Qt.StrongFocus)
        self.setToolTip("Drag to rotate, wheel to zoom")
        self.structure = None
        self.yaw = -32.0
        self.pitch = 16.0
        self.zoom = 1.0
        self.show_images = False
        self._drag_from = None

    # ---------- state --------------------------------------------------
    def set_structure(self, structure):
        self.structure = structure
        self.reset_view()

    def reset_view(self):
        self.yaw, self.pitch, self.zoom = -32.0, 16.0, 1.0
        self.update()

    def set_images(self, on):
        self.show_images = bool(on)
        self.update()

    def rotate(self, dyaw, dpitch):
        self.yaw = (self.yaw + dyaw) % 360.0
        self.pitch = max(-89.0, min(89.0, self.pitch + dpitch))
        self.update()

    def zoom_by(self, factor):
        self.zoom = max(0.15, min(9.0, self.zoom * factor))
        self.update()

    # ---------- geometry ----------------------------------------------
    def _cartesian(self, frac):
        a, b, c = self.structure["cell"]
        return [frac[0] * a[i] + frac[1] * b[i] + frac[2] * c[i] for i in range(3)]

    def _rotate(self, point):
        x, y, z = point
        cy, sy = math.cos(math.radians(self.yaw)), math.sin(math.radians(self.yaw))
        cp, sp = math.cos(math.radians(self.pitch)), math.sin(math.radians(self.pitch))
        x1 = x * cy + z * sy
        z1 = -x * sy + z * cy
        y1 = y * cp - z1 * sp
        z2 = y * sp + z1 * cp
        return x1, y1, z2

    def _corners(self):
        """The eight cell corners in cartesian coordinates."""
        a, b, c = self.structure["cell"]
        out = []
        for i in (0, 1):
            for j in (0, 1):
                for k in (0, 1):
                    out.append([i * a[n] + j * b[n] + k * c[n] for n in range(3)])
        return out

    # ---------- painting ----------------------------------------------
    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        self._paint(painter, self.width(), self.height())
        painter.end()

    def _paint(self, painter, width, height):
        painter.fillRect(QRectF(0, 0, width, height), QColor("#ffffff"))
        if not self.structure:
            painter.setPen(QColor("#777"))
            painter.drawText(QRectF(0, 0, width, height), Qt.AlignCenter,
                             "Load a structure to see its cell")
            return

        corners = self._corners()
        centre = [sum(c[i] for c in corners) / 8.0 for i in range(3)]
        rotated = [self._rotate([c[i] - centre[i] for i in range(3)]) for c in corners]
        xs = [p[0] for p in rotated]
        ys = [p[1] for p in rotated]
        span_x = max(0.5, max(xs) - min(xs))
        span_y = max(0.5, max(ys) - min(ys))
        scale = min((width - 56) / span_x, (height - 56) / span_y) * self.zoom
        mid_x = (max(xs) + min(xs)) / 2.0
        mid_y = (max(ys) + min(ys)) / 2.0

        def screen(point):
            x, y, z = self._rotate([point[i] - centre[i] for i in range(3)])
            return (width / 2.0 + (x - mid_x) * scale,
                    height / 2.0 - (y - mid_y) * scale, z)

        # atoms: the home cell at full strength, its neighbours dimmed behind it
        a, b, c = self.structure["cell"]
        home, images_drawn = [], []
        translations = [(0, 0, 0)]
        if self.show_images:
            translations += [(i, j, k) for i in (-1, 0, 1) for j in (-1, 0, 1)
                             for k in (-1, 0, 1) if (i, j, k) != (0, 0, 0)][:MAX_IMAGES]
        for element, fx, fy, fz in self.structure["atoms"]:
            base = self._cartesian([fx, fy, fz])
            for (i, j, k) in translations:
                shift = [i * a[n] + j * b[n] + k * c[n] for n in range(3)]
                pos = [base[n] + shift[n] for n in range(3)]
                x, y, depth = screen(pos)
                if not (-100 < x < width + 100 and -100 < y < height + 100):
                    continue
                item = (depth, x, y, element)
                (home if (i, j, k) == (0, 0, 0) else images_drawn).append(item)
                if len(home) + len(images_drawn) >= MAX_ATOMS_DRAWN:
                    break

        for depth, x, y, element in sorted(images_drawn, key=lambda item: item[0]):
            radius = max(2.0, radius_for(element) * 0.32 * scale)
            ghost = colour_for(element)
            ghost.setAlpha(70)
            painter.setBrush(ghost)
            painter.setPen(Qt.NoPen)
            painter.drawEllipse(QPointF(x, y), radius, radius)

        # the cell itself, thin and grey, above the neighbours and below the atoms
        painter.setPen(QPen(QColor("#9a9a94"), 1.2))
        edges = [(0, 1), (2, 3), (4, 5), (6, 7), (0, 2), (1, 3), (4, 6), (5, 7),
                 (0, 4), (1, 5), (2, 6), (3, 7)]
        for i, j in edges:
            x1, y1, _ = screen(corners[i])
            x2, y2, _ = screen(corners[j])
            painter.drawLine(QPointF(x1, y1), QPointF(x2, y2))

        label_font = QFont()
        label_font.setPointSize(8)
        painter.setFont(label_font)
        for vec, name in ((a, "a"), (b, "b"), (c, "c")):
            mid = [vec[i] * 0.5 for i in range(3)]
            x, y, _ = screen(mid)
            painter.setPen(QColor("#7a7a74"))
            painter.drawText(QPointF(x + 4, y - 4), name)

        for depth, x, y, element in sorted(home, key=lambda item: item[0]):
            radius = max(3.0, radius_for(element) * 0.32 * scale)
            base_colour = colour_for(element)
            gradient = QRadialGradient(QPointF(x - radius * 0.35, y - radius * 0.35),
                                       radius * 1.35)
            gradient.setColorAt(0.0, base_colour.lighter(165))
            gradient.setColorAt(0.55, base_colour)
            gradient.setColorAt(1.0, base_colour.darker(150))
            painter.setBrush(gradient)
            painter.setPen(QPen(base_colour.darker(185), 0.8))
            painter.drawEllipse(QPointF(x, y), radius, radius)

        self._legend(painter, width, height)

    def _legend(self, painter, width, height):
        counts = {}
        for element, *_ in self.structure["atoms"]:
            counts[element] = counts.get(element, 0) + 1
        font = QFont()
        font.setPointSize(8)
        painter.setFont(font)
        x = 10.0
        y = height - 10.0
        for element in sorted(counts):
            painter.setBrush(colour_for(element))
            painter.setPen(QPen(colour_for(element).darker(170), 0.8))
            painter.drawEllipse(QPointF(x + 5, y - 5), 5, 5)
            text = "%s %d" % (element, counts[element])
            painter.setPen(QColor("#333"))
            painter.drawText(QPointF(x + 14, y - 1), text)
            x += 18 + painter.fontMetrics().horizontalAdvance(text) + 10

    # ---------- interaction --------------------------------------------
    def mousePressEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_from = event.position()
            self.setCursor(Qt.ClosedHandCursor)

    def mouseMoveEvent(self, event):
        if self._drag_from is None:
            return
        delta = event.position() - self._drag_from
        self._drag_from = event.position()
        self.rotate(delta.x() * 0.6, delta.y() * 0.6)

    def mouseReleaseEvent(self, event):
        if event.button() == Qt.LeftButton:
            self._drag_from = None
            self.unsetCursor()

    def wheelEvent(self, event):
        steps = event.angleDelta().y() / 120.0
        self.zoom_by(1.12 ** steps)

    def keyPressEvent(self, event):
        if event.key() in (Qt.Key_R, Qt.Key_Home):
            self.reset_view()
        else:
            super().keyPressEvent(event)

    # ---------- export --------------------------------------------------
    def render_image(self):
        """What is on screen, at the screen's own pixel density."""
        ratio = self.devicePixelRatioF() or 1.0
        image = QImage(int(self.width() * ratio), int(self.height() * ratio),
                       QImage.Format_ARGB32_Premultiplied)
        image.setDevicePixelRatio(ratio)
        image.fill(Qt.white)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.Antialiasing, True)
        painter.setRenderHint(QPainter.TextAntialiasing, True)
        painter.scale(ratio, ratio)
        self._paint(painter, self.width(), self.height())
        painter.end()
        return image
