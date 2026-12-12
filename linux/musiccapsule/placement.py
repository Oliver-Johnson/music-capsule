"""Putting the capsule's window where it should be, on X11 (including
XWayland) and as a Wayland layer-shell surface. See backend.py for which
is used when."""

from gi.repository import Gdk, Gtk

try:
    import gi
    gi.require_version("GtkLayerShell", "0.1")
    from gi.repository import GtkLayerShell
except (ImportError, ValueError):
    GtkLayerShell = None


def is_wayland_display(display):
    return "wayland" in type(display).__name__.lower()


def layer_shell_works():
    if GtkLayerShell is None:
        return False
    check = getattr(GtkLayerShell, "is_supported", None)
    return check() if check is not None else True


class X11Placement:
    """An X11 window placed by coordinates. "dock" asks the window manager
    for a panel-like window that stays on top on every workspace; "popup"
    bypasses the window manager altogether."""

    name = "x11"
    global_pointer = True

    def __init__(self, kind):
        self.kind = "popup" if kind == "popup" else "dock"

    def window_type(self):
        return Gtk.WindowType.POPUP if self.kind == "popup" else Gtk.WindowType.TOPLEVEL

    def setup(self, win):
        win.set_decorated(False)
        if self.kind == "dock":
            win.set_type_hint(Gdk.WindowTypeHint.DOCK)
            win.set_keep_above(True)
            win.stick()
            win.set_skip_taskbar_hint(True)
            win.set_skip_pager_hint(True)
            # Clicking the capsule never takes focus from the app you're in.
            win.set_accept_focus(False)
            win.set_focus_on_map(False)

    def move(self, win, x, y, monitor):
        win.move(int(round(x)), int(round(y)))

    def pointer(self, win):
        seat = win.get_display().get_default_seat()
        _screen, x, y = seat.get_pointer().get_position()
        return x, y

    def usable_area(self, monitor):
        return monitor.get_workarea()

    def keep_on_top(self, win):
        # Some apps push themselves above other always-on-top windows.
        gdk_window = win.get_window()
        if gdk_window is not None and self.kind == "dock":
            gdk_window.raise_()

    def fullscreen_on(self, win, monitor):
        """True if the active window fills the whole of the monitor."""
        try:
            active = win.get_screen().get_active_window()
        except Exception:
            return False
        if active is None or active == win.get_window():
            return False
        try:
            if active.get_type_hint() in (Gdk.WindowTypeHint.DESKTOP, Gdk.WindowTypeHint.DOCK):
                return False
            if active.get_state() & Gdk.WindowState.FULLSCREEN:
                return True
            ext = active.get_frame_extents()
        except Exception:
            return False
        geo = monitor.get_geometry()
        return (ext.x <= geo.x and ext.y <= geo.y and ext.x + ext.width >= geo.x + geo.width
                and ext.y + ext.height >= geo.y + geo.height)


class LayerPlacement:
    """A layer-shell surface, anchored to the top left of a monitor and
    placed with margins. It sits in the top layer, so full-screen windows
    cover it without the capsule having to watch for them."""

    name = "layer-shell"
    global_pointer = False

    def __init__(self):
        self.monitor = None

    def window_type(self):
        return Gtk.WindowType.TOPLEVEL

    def setup(self, win):
        win.set_decorated(False)
        GtkLayerShell.init_for_window(win)
        GtkLayerShell.set_namespace(win, "music-capsule")
        GtkLayerShell.set_layer(win, GtkLayerShell.Layer.TOP)
        if hasattr(GtkLayerShell, "set_keyboard_mode"):
            GtkLayerShell.set_keyboard_mode(win, GtkLayerShell.KeyboardMode.NONE)
        else:
            GtkLayerShell.set_keyboard_interactivity(win, False)
        GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.TOP, True)
        GtkLayerShell.set_anchor(win, GtkLayerShell.Edge.LEFT, True)
        # Stay clear of panels that reserve space (a top bar, say).
        GtkLayerShell.set_exclusive_zone(win, 0)

    def move(self, win, x, y, monitor):
        if monitor is not None and monitor != self.monitor:
            self.monitor = monitor
            GtkLayerShell.set_monitor(win, monitor)
        mon = self.monitor or monitor
        geo = mon.get_geometry() if mon is not None else Gdk.Rectangle()
        GtkLayerShell.set_margin(win, GtkLayerShell.Edge.LEFT, int(round(x - geo.x)))
        GtkLayerShell.set_margin(win, GtkLayerShell.Edge.TOP, int(round(y - geo.y)))

    def pointer(self, win):
        return None

    def usable_area(self, monitor):
        # The compositor keeps the surface clear of panels itself.
        return monitor.get_geometry()

    def keep_on_top(self, win):
        pass

    def fullscreen_on(self, win, monitor):
        return False


def monitor_at(display, x, y):
    return display.get_monitor_at_point(int(round(x)), int(round(y)))


def contains(monitor, x, y):
    g = monitor.get_geometry()
    return g.x <= x < g.x + g.width and g.y <= y <= g.y + g.height


def all_monitors(display):
    return [display.get_monitor(i) for i in range(display.get_n_monitors())]
