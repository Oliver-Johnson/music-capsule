"""Settings you might want to change.

Rather than editing this file (an update would replace it), put the ones you
want to change in ~/.config/music-capsule/settings.ini, for example:

    [capsule]
    PreferredApp = vlc
    TopOffset = 40

then restart the capsule. Names are the same as below; true/false, numbers
and words are all fine.
"""

import configparser
import os

from . import paths


class Settings:
    # The media app to follow, matched against the end of its MPRIS name
    # (org.mpris.MediaPlayer2.spotify) and the name it gives itself. If it
    # isn't playing and another app is (a YouTube tab, say), the capsule
    # shows that instead while it plays. Set FollowOtherApps to false to only
    # ever show the preferred app.
    PreferredApp = "Spotify"
    FollowOtherApps = True

    # Expand for a few seconds when the song changes.
    ExpandOnTrackChange = True
    TrackChangeShowMs = 3500

    # How long the mouse has to rest on the capsule before it expands, and
    # how long after it leaves before it shrinks back.
    HoverExpandDelayMs = 140
    CollapseDelayMs = 650

    # Hide when no media app is open, and while a window is full screen on
    # the same display (slideshows, videos, games). On GNOME and layer-shell
    # desktops the desktop itself puts full-screen windows over the capsule;
    # on GNOME, False keeps it above them instead.
    HideWhenNoMedia = True
    HideDuringFullScreen = True

    # Gap between the top of the screen (below any top panel) and the capsule.
    TopOffset = 8

    # How see-through the smoked glass is: 0 = clear, 1 = solid.
    GlassOpacity = 0.74

    # Spotify on Linux gives its cover art as a web address on Spotify's image
    # server rather than as a file. Showing it means downloading it from
    # there, which is the only network connection the capsule would ever
    # make, so it's off unless you turn it on. Covers that apps give as files
    # (browsers, most local players) always show.
    FetchCoverArt = False

    # How the window is made on X11 (and on GNOME, which runs it through
    # XWayland): "dock" (a panel-like window that stays on top) or "popup"
    # (a window the window manager doesn't manage at all). Try "popup" if
    # your window manager puts the capsule somewhere odd.
    X11WindowType = "dock"

    # On Wayland desktops that support it (KDE Plasma, Sway, Hyprland and
    # others) the capsule is a layer-shell surface. "x11" runs it through
    # XWayland instead, as on GNOME.
    WaylandMode = "auto"


def settings_file():
    return os.path.join(paths.config_dir(), "settings.ini")


def _convert(text, default):
    text = text.strip()
    if isinstance(default, bool):
        low = text.lower()
        if low in ("1", "true", "yes", "on"):
            return True
        if low in ("0", "false", "no", "off"):
            return False
        raise ValueError("expected true or false, not " + repr(text))
    if isinstance(default, int):
        return int(text)
    if isinstance(default, float):
        return float(text)
    return text.strip('"').strip("'")


def load(path=None):
    """Applies settings.ini on top of the defaults. Returns a list of
    problems (unknown names, bad values) so they can be logged."""
    path = path or settings_file()
    problems = []
    if not os.path.isfile(path):
        return problems
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str  # keep the names' capitals
    try:
        with open(path, encoding="utf-8") as f:
            parser.read_file(f)
    except (OSError, configparser.Error) as e:
        return ["couldn't read " + path + ": " + str(e)]
    known = {k.lower(): k for k in vars(Settings) if not k.startswith("_")}
    for section in parser.sections():
        for name, value in parser.items(section):
            key = known.get(name.lower())
            if key is None:
                problems.append("unknown setting " + name)
                continue
            try:
                setattr(Settings, key, _convert(value, getattr(Settings, key)))
            except ValueError as e:
                problems.append(name + ": " + str(e))
    return problems
