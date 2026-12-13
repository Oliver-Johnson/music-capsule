"""Putting the capsule's window where it should be, on X11 (including
XWayland) and as a Wayland layer-shell surface. See backend.py for which
is used when."""

from gi.repository import Gdk, Gtk

from .backend import is_gnome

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
    fills_display = False

    def __init__(self, kind, over_full_screen=False):
        self.kind = "popup" if kind == "popup" else "dock"
        # GNOME's window manager already keeps a dock above ordinary windows,
        # and puts it below a full-screen window, Wayland apps' included,
        # which the capsule can't see for itself through XWayland. Asking to
        # be kept above as well would put it over full-screen windows too, so
        # it only asks when it's meant to stay over them.
        self.keep_above = over_full_screen or not is_gnome()

    def window_type(self):
        return Gtk.WindowType.POPUP if self.kind == "popup" else Gtk.WindowType.TOPLEVEL

    def setup(self, win):
        win.set_decorated(False)
        if self.kind == "dock":
            win.set_type_hint(Gdk.WindowTypeHint.DOCK)
            win.set_keep_above(self.keep_above)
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
    """A layer-shell surface that fills a monitor (less any panels that
    reserve space), with the capsule drawn at its place inside it. Only the
    glass takes the mouse, so the rest of the surface lets clicks through. It
    sits in the top layer, so full-screen windows cover it without the
    capsule having to watch for them.

    The surface itself never moves: moving the capsule just draws it
    somewhere else. A surface placed with margins lagged when dragged.
    Compositors may animate layer surfaces that move (Hyprland does by
    default), and Wayland gives the mouse's position relative to the
    surface, so every drag step was measured from where the animation had
    got to: the capsule trailed the mouse, then overshot and bounced."""

    name = "layer-shell"
    global_pointer = False
    fills_display = True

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
        for edge in (GtkLayerShell.Edge.TOP, GtkLayerShell.Edge.BOTTOM,
                     GtkLayerShell.Edge.LEFT, GtkLayerShell.Edge.RIGHT):
            GtkLayerShell.set_anchor(win, edge, True)
        # Stay clear of panels that reserve space (a top bar, say).
        GtkLayerShell.set_exclusive_zone(win, 0)

    def move(self, win, x, y, monitor):
        """Only changes the monitor: the capsule draws itself at (x, y)."""
        if monitor is not None and monitor != self.monitor:
            self.monitor = monitor
            GtkLayerShell.set_monitor(win, monitor)

    def origin(self):
        """Where the surface's top left corner counts as being, in the
        coordinates the capsule is placed in."""
        geo = geometry(self.monitor) if self.monitor is not None else Gdk.Rectangle()
        return geo.x, geo.y

    def pointer(self, win):
        return None

    def usable_area(self, monitor):
        # The compositor keeps the surface clear of panels itself.
        return geometry(monitor)

    def keep_on_top(self, win):
        pass

    def fullscreen_on(self, win, monitor):
        return False


def _rect(x, y, w, h):
    r = Gdk.Rectangle()
    r.x, r.y, r.width, r.height = x, y, w, h
    return r


def _overlap(a, b):
    return (a.x < b.x + b.width and b.x < a.x + a.width
            and a.y < b.y + b.height and b.y < a.y + a.height)


def layout(display):
    """Each monitor with its rectangle on the desktop.

    GTK 3 on Wayland can report a display at its position and size divided
    by its scale (seen with a rotated display at 200%), which puts it on top
    of another display. Displays never overlap, so a rectangle that does,
    and stops doing so when multiplied back up by its scale, is corrected.
    Without this, the capsule moved to such a display was drawn off its
    edge, out of sight."""
    mons = all_monitors(display)
    rects = [m.get_geometry() for m in mons]
    for i, m in enumerate(mons):
        s = m.get_scale_factor()
        others = rects[:i] + rects[i + 1:]
        if s <= 1 or not any(_overlap(rects[i], o) for o in others):
            continue
        g = rects[i]
        big = _rect(g.x * s, g.y * s, g.width * s, g.height * s)
        if not any(_overlap(big, o) for o in others):
            rects[i] = big
    return list(zip(mons, rects))


def geometry(monitor):
    for m, r in layout(monitor.get_display()):
        if m == monitor:
            return r
    return monitor.get_geometry()


def monitor_at(display, x, y):
    """The display at a point, or the nearest one to it."""
    best, best_d = None, None
    for m, r in layout(display):
        dx = max(r.x - x, 0, x - (r.x + r.width - 1))
        dy = max(r.y - y, 0, y - (r.y + r.height - 1))
        d = dx * dx + dy * dy
        if best is None or d < best_d:
            best, best_d = m, d
    return best if best is not None else display.get_monitor_at_point(int(round(x)), int(round(y)))


def contains(monitor, x, y):
    g = geometry(monitor)
    return g.x <= x < g.x + g.width and g.y <= y <= g.y + g.height


def all_monitors(display):
    return [display.get_monitor(i) for i in range(display.get_n_monitors())]
