"""Talking to a capsule that's already running, over D-Bus. Nothing here
loads GTK, so these work before the display is chosen (and over SSH)."""

from gi.repository import Gio, GLib

from . import APP_ID

# Options that only mean something to a capsule that's already running.
CONTROL_OPTIONS = ("--hide", "--peek", "--snapshot", "--demo-end", "--quit", "--reset-position")


def is_running():
    """True if a capsule already owns the app's D-Bus name."""
    try:
        bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        reply = bus.call_sync("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                              "NameHasOwner", GLib.Variant("(s)", (APP_ID,)), None,
                              Gio.DBusCallFlags.NONE, 2000, None)
        return bool(reply.unpack()[0])
    except GLib.Error:
        return False


def forward(argv):
    """Passes options to the running capsule, which handles them in
    App.do_command_line. Returns its exit status."""
    remote = Gio.Application(application_id=APP_ID, flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
    return remote.run(argv)
