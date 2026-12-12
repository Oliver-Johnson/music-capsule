"""Chooses how the capsule's window is made, before GTK loads.

 * X11 sessions: an ordinary X11 window, kept on top.
 * Wayland desktops with the layer-shell protocol (KDE Plasma, Sway,
   Hyprland, COSMIC and others): a layer-shell surface, the same kind of
   surface panels and docks use. Needs gtk-layer-shell.
 * GNOME on Wayland has no layer-shell, and Wayland doesn't let ordinary
   windows place themselves or stay on top, so there the capsule runs
   through XWayland, which does.

Nothing here imports GTK: GDK_BACKEND only works if it's set first."""

import os


def is_wayland_session():
    return bool(os.environ.get("WAYLAND_DISPLAY")) or os.environ.get("XDG_SESSION_TYPE") == "wayland"


def is_gnome():
    return "gnome" in os.environ.get("XDG_CURRENT_DESKTOP", "").lower().split(":")


def layer_shell_installed():
    try:
        import gi
        gi.require_version("GtkLayerShell", "0.1")
        return True
    except (ImportError, ValueError):
        return False


def choose(wayland_mode):
    """Sets GDK_BACKEND=x11 when the capsule should go through XWayland.
    Returns a short description for events.log."""
    if os.environ.get("GDK_BACKEND"):
        return "GDK_BACKEND=" + os.environ["GDK_BACKEND"] + " (set outside the capsule)"
    if not is_wayland_session():
        return "X11"
    if wayland_mode != "x11" and not is_gnome() and layer_shell_installed():
        return "Wayland layer-shell"
    if not os.environ.get("DISPLAY"):
        return "Wayland, but no XWayland display and no layer-shell"
    os.environ["GDK_BACKEND"] = "x11"
    if wayland_mode == "x11":
        reason = "WaylandMode = x11"
    elif is_gnome():
        reason = "GNOME has no layer-shell"
    else:
        reason = "gtk-layer-shell isn't installed"
    return "XWayland (" + reason + ")"
