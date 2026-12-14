"""The menu (on the capsule and the tray icon) and the tray icon itself.

The tray icon uses AppIndicator (a StatusNotifierItem), which KDE and most
other desktops show. GNOME needs the "AppIndicator and KStatusNotifierItem
Support" extension, which Ubuntu turns on by default. If the library isn't
installed there's simply no tray icon: the right-click menu on the capsule
and the music-capsule command do everything it does."""

import os

import gi
from gi.repository import Gtk

from . import APP_ID, APP_NAME, VERSION, log

try:
    gi.require_version("AyatanaAppIndicator3", "0.1")
    from gi.repository import AyatanaAppIndicator3 as AppIndicator
except (ImportError, ValueError):
    try:
        gi.require_version("AppIndicator3", "0.1")
        from gi.repository import AppIndicator3 as AppIndicator
    except (ImportError, ValueError):
        AppIndicator = None

# The icon has a folder to itself: some trays (Quickshell's, for one) take
# any file named like the icon in this folder, and next to the launcher that
# was the music-capsule script, which they then showed as a broken icon.
ICON_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "icons")
ICON_NAME = "music-capsule"


class Menus:
    """Builds the menu as many times as it's needed (the tray keeps one, the
    capsule pops up another) and keeps their ticks in step."""

    def __init__(self, show_changed, reset, startup_changed, quit, is_shown, is_startup):
        self._show_changed = show_changed
        self._reset = reset
        self._startup_changed = startup_changed
        self._quit = quit
        self._is_shown = is_shown
        self._is_startup = is_startup
        self._checks = []
        self._syncing = False
        self._popup = None

    def make(self):
        menu = Gtk.Menu()
        show = Gtk.CheckMenuItem(label="Show capsule")
        show.connect("toggled", lambda item: self._on_check(item, self._show_changed))
        reset = Gtk.MenuItem(label="Move back to top centre")
        reset.connect("activate", lambda item: self._reset())
        startup = Gtk.CheckMenuItem(label="Start when you sign in")
        startup.connect("toggled", lambda item: self._on_check(item, self._startup_changed))
        quit_item = Gtk.MenuItem(label="Quit")
        quit_item.connect("activate", lambda item: self._quit())
        for item in (show, reset, startup, Gtk.SeparatorMenuItem(), quit_item):
            menu.append(item)
        self._checks.append((show, startup))
        menu.show_all()
        self.sync()
        return menu

    def _on_check(self, item, handler):
        if self._syncing:
            return
        handler(item.get_active())
        self.sync()

    def sync(self):
        self._syncing = True
        try:
            for show, startup in self._checks:
                show.set_active(self._is_shown())
                startup.set_active(self._is_startup())
        finally:
            self._syncing = False

    def popup(self, event):
        if self._popup is None:
            self._popup = self.make()
        self.sync()
        self._popup.popup_at_pointer(event)


class Tray:
    def __init__(self, menus):
        self.indicator = None
        if AppIndicator is None:
            log.note("no tray icon: the AppIndicator library isn't installed")
            return
        try:
            ind = AppIndicator.Indicator.new(APP_ID, ICON_NAME, AppIndicator.IndicatorCategory.APPLICATION_STATUS)
            ind.set_icon_theme_path(ICON_DIR)
            ind.set_title(APP_NAME + " " + VERSION)
            menu = menus.make()
            ind.set_menu(menu)
            # A middle click shows or hides the capsule.
            ind.set_secondary_activate_target(menu.get_children()[0])
            ind.set_status(AppIndicator.IndicatorStatus.ACTIVE)
            self.indicator = ind
        except Exception as e:
            log.error(e, "making the tray icon")

    def close(self):
        if self.indicator is not None:
            self.indicator.set_status(AppIndicator.IndicatorStatus.PASSIVE)
