"""Where things live, following the XDG base directory rules."""

import os
import tempfile


def _xdg(var, fallback):
    value = os.environ.get(var, "")
    # The spec says relative paths are invalid and must be ignored.
    if value and os.path.isabs(value):
        return value
    return os.path.join(os.path.expanduser("~"), fallback)


def config_dir():
    return os.path.join(_xdg("XDG_CONFIG_HOME", ".config"), "music-capsule")


def state_dir():
    """Logs and the saved position: ~/.local/state/music-capsule."""
    return os.path.join(_xdg("XDG_STATE_HOME", os.path.join(".local", "state")), "music-capsule")


def autostart_dir():
    return os.path.join(_xdg("XDG_CONFIG_HOME", ".config"), "autostart")


def snapshot_path():
    return os.path.join(tempfile.gettempdir(), "music-capsule-snapshot.png")
