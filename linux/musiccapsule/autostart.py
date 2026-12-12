"""Start when you sign in: a .desktop file in ~/.config/autostart, the place
every Linux desktop looks. It's easy to see and remove by hand."""

import os
import re

from . import APP_ID, APP_NAME, paths

_RESERVED = re.compile(r"[\s\"'\\><~|&;$*?#()`]")


def quote(arg):
    """Quotes one argument for an Exec= line, following the Desktop Entry
    specification (quote, then escape again for the file's own escaping)."""
    arg = arg.replace("%", "%%")
    if arg and not _RESERVED.search(arg):
        return arg
    quoted = '"' + re.sub(r'(["`$\\])', r"\\\1", arg) + '"'
    return quoted.replace("\\", "\\\\")


def entry(command, icon):
    return "\n".join([
        "[Desktop Entry]",
        "Type=Application",
        "Name=" + APP_NAME,
        "Comment=A floating glass controller for your music",
        "Exec=" + " ".join(quote(a) for a in command),
        "Icon=" + icon,
        "Terminal=false",
        "X-GNOME-Autostart-enabled=true",
        "",
    ])


def path():
    return os.path.join(paths.autostart_dir(), APP_ID + ".desktop")


def is_enabled():
    try:
        with open(path(), encoding="utf-8") as f:
            text = f.read()
    except OSError:
        return False
    # Desktops switch an entry off by adding Hidden=true rather than deleting it.
    return not re.search(r"^\s*(Hidden\s*=\s*true|X-GNOME-Autostart-enabled\s*=\s*false)\s*$", text,
                         re.IGNORECASE | re.MULTILINE)


def set_enabled(enable, command, icon):
    p = path()
    if not enable:
        try:
            os.remove(p)
        except FileNotFoundError:
            pass
        return
    os.makedirs(os.path.dirname(p), exist_ok=True)
    tmp = p + ".new"
    with open(tmp, "w", encoding="utf-8") as f:
        f.write(entry(command, icon))
    os.replace(tmp, p)


def refresh(command, icon):
    """If it's switched on, make sure it points at this copy of the capsule.
    Run at every start, so it follows the capsule if its folder moves."""
    if is_enabled():
        set_enabled(True, command, icon)
