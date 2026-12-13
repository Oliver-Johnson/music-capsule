"""Tests for working out where the displays are, with made-up displays.
Needs GTK 3 for Python, but no display.
Run from the repo folder with:  python3 -m unittest discover -s linux/tests
"""

import os
import sys
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

try:
    import gi
    gi.require_version("Gdk", "3.0")
    gi.require_version("Gtk", "3.0")
    from musiccapsule import placement
except (ImportError, ValueError):
    placement = None


class FakeMonitor:
    def __init__(self, display, x, y, w, h, scale):
        self.display = display
        self.rect = placement._rect(x, y, w, h)
        self.scale = scale

    def get_geometry(self):
        return self.rect

    def get_scale_factor(self):
        return self.scale

    def get_display(self):
        return self.display


class FakeDisplay:
    def __init__(self, *monitors):
        self.monitors = [FakeMonitor(self, *m) for m in monitors]

    def get_n_monitors(self):
        return len(self.monitors)

    def get_monitor(self, i):
        return self.monitors[i]


def rect(r):
    return (r.x, r.y, r.width, r.height)


@unittest.skipIf(placement is None, "GTK 3 for Python isn't installed")
class LayoutTests(unittest.TestCase):
    def test_correct_displays_are_left_alone(self):
        d = FakeDisplay((0, 0, 1280, 720, 2), (1280, 0, 1920, 1080, 1))
        self.assertEqual([rect(r) for _, r in placement.layout(d)],
                         [(0, 0, 1280, 720), (1280, 0, 1920, 1080)])

    def test_display_reported_at_half_size_is_scaled_back_up(self):
        # A rotated 4K-tall display at 200%, below a laptop at 150%, as GTK 3
        # reported them on Hyprland: the second at half its real place and size.
        d = FakeDisplay((0, 0, 1280, 720, 2), (50, 360, 540, 270, 2))
        self.assertEqual([rect(r) for _, r in placement.layout(d)],
                         [(0, 0, 1280, 720), (100, 720, 1080, 540)])

    def test_point_below_the_laptop_is_on_the_second_display(self):
        d = FakeDisplay((0, 0, 1280, 720, 2), (50, 360, 540, 270, 2))
        laptop, hdmi = d.monitors
        self.assertIs(placement.monitor_at(d, 640, 300), laptop)
        self.assertIs(placement.monitor_at(d, 600, 1000), hdmi)
        # Off every display: the nearest one.
        self.assertIs(placement.monitor_at(d, 2000, 100), laptop)
        self.assertIs(placement.monitor_at(d, 600, 1500), hdmi)
        self.assertEqual(rect(placement.geometry(hdmi)), (100, 720, 1080, 540))
        self.assertTrue(placement.contains(hdmi, 300, 800))
        self.assertFalse(placement.contains(hdmi, 300, 400))

    def test_overlap_that_scaling_does_not_fix_is_left_alone(self):
        d = FakeDisplay((0, 0, 1280, 720, 1), (100, 100, 800, 600, 2))
        self.assertEqual(rect(placement.layout(d)[1][1]), (100, 100, 800, 600))


if __name__ == "__main__":
    unittest.main()
