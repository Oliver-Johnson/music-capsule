"""The running app: one capsule per sign-in, controlled by its menus and by
the music-capsule command (which forwards its options here over D-Bus)."""

import os
import signal

from gi.repository import Gio, GLib, Gtk

from . import APP_ID, autostart, log, paths, tray
from .capsule import Capsule
from .mpris import MediaController
from .volume import AppVolume


def _idle(fn):
    def run():
        fn()
        return False
    GLib.idle_add(run)


class App(Gtk.Application):
    def __init__(self, placement, command, icon):
        Gtk.Application.__init__(self, application_id=APP_ID,
                                 flags=Gio.ApplicationFlags.HANDLES_COMMAND_LINE)
        self.placement = placement
        self.command = command  # how to start this copy, for autostart
        self.icon = icon
        self.capsule = None
        self.media = None
        self.tray = None
        self.quitting = False

    def do_startup(self):
        Gtk.Application.do_startup(self)
        self.hold()
        self.media = MediaController()
        self.volume = AppVolume(post=_idle)
        self.capsule = Capsule(self.media, self.volume, self.placement)
        self.menus = tray.Menus(
            show_changed=lambda on: self.capsule.set_user_hidden(not on),
            reset=lambda: self.capsule.reset_position(),
            startup_changed=self.set_startup,
            quit=lambda: self.quit_app("Quit chosen from the menu"),
            is_shown=lambda: not self.capsule.user_hidden,
            is_startup=autostart.is_enabled)
        self.capsule.menu_requested = self.menus.popup
        self.tray = tray.Tray(self.menus)
        try:
            autostart.refresh(self.command, self.icon)
        except OSError as e:
            log.error(e, "updating the autostart entry")

        self.media.start()
        self.capsule.start()
        self._watch_system()
        log.heartbeat()
        GLib.timeout_add_seconds(600, lambda: log.heartbeat() or True)

    def do_command_line(self, command_line):
        args = command_line.get_arguments()[1:]
        remote = command_line.get_is_remote()
        for arg in args:
            try:
                self.handle(arg, remote)
            except Exception as e:
                log.error(e, "handling " + arg)
        return 0

    def handle(self, arg, remote):
        c = self.capsule
        if arg == "--toggle":
            if remote:
                self.set_shown(c.user_hidden)
        elif arg == "--show":
            self.set_shown(True)
        elif arg == "--hide":
            self.set_shown(False)
        elif arg == "--peek":
            c.peek(6000)
        elif arg == "--snapshot" or arg.startswith("--snapshot="):
            path = arg.split("=", 1)[1] if "=" in arg else paths.snapshot_path()
            c.save_snapshot(path)
        elif arg == "--demo":
            self.media.start_demo()
        elif arg == "--demo-end":
            self.media.end_demo()
        elif arg == "--reset-position":
            c.reset_position()
        elif arg == "--quit":
            self.quit_app("asked to quit by the music-capsule command")
        elif arg != "--startup":
            log.note("ignored unknown option " + arg)

    def set_shown(self, shown):
        self.capsule.set_user_hidden(not shown)
        self.menus.sync()

    def set_startup(self, enable):
        try:
            autostart.set_enabled(enable, self.command, self.icon)
        except OSError as e:
            log.error(e, "changing the autostart entry")

    def quit_app(self, why):
        if self.quitting:
            return
        self.quitting = True
        log.note(why)
        if self.media is not None:
            self.media.stop()
        if self.capsule is not None:
            self.capsule.shutdown()
        if self.tray is not None:
            self.tray.close()
        self.release()
        self.quit()

    # ---- notes for events.log ------------------------------------------------

    def _watch_system(self):
        def on_signal(name, why):
            def handler():
                self.quit_app("asked to quit (" + name + ")" + why)
                return False
            return handler

        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGTERM,
                             on_signal("SIGTERM", ", usually because you're signing out or the computer is shutting down"))
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGINT, on_signal("SIGINT", ", Ctrl+C in a terminal"))
        GLib.unix_signal_add(GLib.PRIORITY_DEFAULT, signal.SIGHUP, on_signal("SIGHUP", ", its terminal closed"))

        # Sleep, wake and shutdown are noted too, in case trouble ever lines
        # up with them.
        try:
            system = Gio.bus_get_sync(Gio.BusType.SYSTEM, None)
        except GLib.Error:
            return

        def on_login1(bus, sender, path, iface, name, params):
            starting = params.unpack()[0]
            if name == "PrepareForSleep":
                log.note("going to sleep" if starting else "woke up")
            elif name == "PrepareForShutdown" and starting:
                log.note("the computer is shutting down or restarting")

        for member in ("PrepareForSleep", "PrepareForShutdown"):
            system.signal_subscribe("org.freedesktop.login1", "org.freedesktop.login1.Manager", member,
                                    "/org/freedesktop/login1", None, Gio.DBusSignalFlags.NONE, on_login1)
        self._system_bus = system


def icon_for(launcher_dir):
    installed = os.path.join(GLib.get_user_data_dir(), "icons", "hicolor", "scalable", "apps", APP_ID + ".svg")
    if os.path.exists(installed):
        return APP_ID
    return os.path.join(launcher_dir, "musiccapsule", "icons", "music-capsule.svg")
