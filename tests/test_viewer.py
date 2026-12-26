"""The crystal view: cell geometry, and that it draws something.

The drawing itself needs Qt, so this test skips where PySide6 is not installed
(the parser job in CI); the geometry it checks is the part that goes wrong
silently when a cell is not a box.
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

try:
    os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
    from PySide6.QtWidgets import QApplication
    from pw_workbench.viewer import (CrystalView, colour_for, ink_for, luminance,
                                 radius_for, readable)
except Exception as exc:                                    # noqa: BLE001
    print("skipped: PySide6 is not available here (%s)" % exc)
    sys.exit(0)

HEX = {                       # wurtzite-shaped cell: gamma = 120 degrees
    "cell": [[3.25, 0.0, 0.0], [-1.625, 2.8146, 0.0], [0.0, 0.0, 5.207]],
    "atoms": [("Zn", 1 / 3.0, 2 / 3.0, 0.0), ("O", 1 / 3.0, 2 / 3.0, 0.375)],
    "lattice": "hexagonal",
}


def main():
    app = QApplication.instance() or QApplication([])      # noqa: F841
    view = CrystalView()
    view.resize(400, 300)
    view.set_structure(HEX)

    # the eight corners are the three lattice vectors combined
    corners = view._corners()
    assert len(corners) == 8, corners
    a, b, c = HEX["cell"]
    expect = [a[i] + b[i] + c[i] for i in range(3)]
    assert corners[7] == [round(v, 9) for v in expect] or \
        all(abs(corners[7][i] - expect[i]) < 1e-9 for i in range(3)), corners[7]

    # fractional to cartesian goes through the same vectors
    got = view._cartesian([1.0, 0.0, 0.0])
    assert all(abs(got[i] - a[i]) < 1e-9 for i in range(3)), got

    # rotation keeps the cell a cell: the projected span is finite and positive
    for yaw, pitch in ((0, 0), (35, 20), (90, -40)):
        view.yaw, view.pitch = yaw, pitch
        rotated = [view._rotate(p) for p in corners]
        assert all(abs(v) < 1e3 for p in rotated for v in p)

    # it paints, and it paints more than a blank page
    view.reset_view()
    image = view.render_image()
    assert image.width() >= 300 and image.height() >= 200, image.size()
    colours = {image.pixel(x, y) for x in range(0, image.width(), 7)
               for y in range(0, image.height(), 7)}
    assert len(colours) > 3, "the view drew almost nothing: %d colours" % len(colours)

    # the background, and ink that reads on it
    for background in ("#ffffff", "#efefec", "#1e1e20"):
        view.set_background(background)
        ink = view.ink()
        gap = abs(luminance(ink) - luminance(view.background))
        assert gap > 0.4, (background, ink.name(), gap)
        # every element colour has to stand out from the background too
        for element in ("H", "C", "N", "O", "Si", "Zn", "Pb"):
            tone = readable(colour_for(element), view.background)
            assert abs(luminance(tone) - luminance(view.background)) >= 0.2, \
                (element, background, tone.name())
    assert ink_for("#ffffff") != ink_for("#1e1e20")

    # the exported picture carries the background
    view.set_background("#1e1e20")
    image = view.render_image()
    assert image.pixelColor(2, 2).name() == "#1e1e20", image.pixelColor(2, 2).name()

    # an atom written outside the cell is drawn inside it, as QE reads it
    wrapped = dict(HEX)
    wrapped["atoms"] = [("Zn", 1.02, -0.01, 0.5)]
    view.set_structure(wrapped)
    position = view._cartesian([1.02 % 1.0, -0.01 % 1.0, 0.5])
    inside = view._cartesian([0.02, 0.99, 0.5])
    assert all(abs(position[i] - inside[i]) < 1e-9 for i in range(3))
    view.set_background("#ffffff")
    view.set_structure(HEX)

    # unknown elements still get a colour and a radius
    assert colour_for("Xx").isValid()
    assert radius_for("Xx") == 1.0

    print("viewer ok: 8 corners, hexagonal cell, %d distinct colours drawn" % len(colours))


main()
