#!/bin/sh
# Installs Music Capsule for you alone, with no sudo:
#   ~/.local/share/music-capsule   the program
#   ~/.local/bin/music-capsule     the command
#   a menu entry and an icon
# Run it again from a newer download to update. To remove it all:
#   ~/.local/share/music-capsule/install.sh --uninstall
set -eu

APP_ID=io.github.Oliver_Johnson.MusicCapsule
here=$(cd "$(dirname "$0")" && pwd)
data=${XDG_DATA_HOME:-$HOME/.local/share}
config=${XDG_CONFIG_HOME:-$HOME/.config}
state=${XDG_STATE_HOME:-$HOME/.local/state}
dest=$data/music-capsule
bin=$HOME/.local/bin
was_running=0

# Closes a running capsule, so the new copy can start in its place.
stop_running() {
    if [ -x "$bin/music-capsule" ] && "$bin/music-capsule" --quit >/dev/null 2>&1; then
        was_running=1
        sleep 1
    fi
}

if [ "${1:-}" = "--uninstall" ]; then
    stop_running
    rm -rf "$dest"
    rm -f "$bin/music-capsule" \
          "$data/applications/$APP_ID.desktop" \
          "$data/icons/hicolor/scalable/apps/$APP_ID.svg" \
          "$config/autostart/$APP_ID.desktop"
    echo "Removed Music Capsule."
    echo "Your settings and logs are still in $config/music-capsule and"
    echo "$state/music-capsule. Delete those folders too if you like."
    exit 0
fi

# The essentials: Python 3 with GTK 3 and cairo. Checked without opening a
# window, so this works over SSH too.
if ! python3 -c 'import gi, gi._gi_cairo, cairo; gi.require_version("Gtk", "3.0"); gi.require_version("PangoCairo", "1.0"); gi.require_version("GdkPixbuf", "2.0")' >/dev/null 2>&1; then
    cat >&2 <<'EOF'
Music Capsule needs Python's GTK 3 bindings, which most desktops already have.
Install them with your package manager, then run this again:

  Ubuntu, Debian, Mint:  sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0
  Fedora:                sudo dnf install python3-gobject gtk3
  Arch, Manjaro:         sudo pacman -S python-gobject python-cairo gtk3
  openSUSE:              sudo zypper install python3-gobject-Gdk python3-gobject-cairo typelib-1_0-Gtk-3_0
EOF
    exit 1
fi

stop_running

mkdir -p "$data" "$bin"
tmp=$dest.new
rm -rf "$tmp"
mkdir -p "$tmp"
# install.sh and the menu entry come along, so the installed copy can
# uninstall itself: ~/.local/share/music-capsule/install.sh --uninstall
cp -R "$here/music-capsule" "$here/musiccapsule" "$here/music-capsule.svg" "$here/install.sh" \
      "$here/$APP_ID.desktop" "$tmp/"
find "$tmp" -name __pycache__ -type d -prune -exec rm -rf {} +
chmod 755 "$tmp/music-capsule" "$tmp/install.sh"
rm -rf "$dest"
mv "$tmp" "$dest"
ln -sf "$dest/music-capsule" "$bin/music-capsule"

mkdir -p "$data/applications" "$data/icons/hicolor/scalable/apps"
cp "$here/music-capsule.svg" "$data/icons/hicolor/scalable/apps/$APP_ID.svg"
sed "s|^Exec=music-capsule|Exec=\"$dest/music-capsule\"|" "$here/$APP_ID.desktop" > "$data/applications/$APP_ID.desktop"
command -v update-desktop-database >/dev/null 2>&1 && update-desktop-database -q "$data/applications" 2>/dev/null || true
command -v gtk-update-icon-cache >/dev/null 2>&1 && gtk-update-icon-cache -q -t "$data/icons/hicolor" 2>/dev/null || true

echo "Installed Music Capsule $("$dest/music-capsule" --version | cut -d' ' -f3) in $dest"

# Optional parts: say what's missing and what it's for.
notes=""
if ! command -v pactl >/dev/null 2>&1; then
    notes="$notes
 - pactl isn't installed, so the volume slider will be greyed out.
   It's in the pulseaudio-utils package (pipewire-pulseaudio's tools on some distros)."
fi
if ! python3 -c 'import gi
try:
    gi.require_version("AyatanaAppIndicator3", "0.1")
except ValueError:
    gi.require_version("AppIndicator3", "0.1")' >/dev/null 2>&1; then
    notes="$notes
 - There will be no tray icon: the AppIndicator library isn't installed
   (gir1.2-ayatanaappindicator3-0.1 on Ubuntu and Debian, libayatana-appindicator-gtk3
   on Fedora and Arch). The right-click menu on the capsule does the same things."
fi
case "${XDG_CURRENT_DESKTOP:-}" in
    *GNOME*) ;;
    *)
        if [ "${XDG_SESSION_TYPE:-}" = wayland ] && ! python3 -c 'import gi; gi.require_version("GtkLayerShell", "0.1")' >/dev/null 2>&1; then
            notes="$notes
 - On this Wayland desktop the capsule works best with gtk-layer-shell
   (gir1.2-gtklayershell-0.1 on Ubuntu and Debian, gtk-layer-shell on Fedora and Arch).
   Without it, it runs through XWayland."
        fi
        ;;
esac
if [ -n "$notes" ]; then
    echo
    echo "Optional extras:$notes"
fi

case ":$PATH:" in
    *":$bin:"*) ;;
    *)
        echo
        echo "Note: $bin isn't in your PATH yet, so type the full path"
        echo "($bin/music-capsule) or sign out and in again."
        ;;
esac

if [ "$was_running" = 1 ]; then
    (cd / && nohup "$bin/music-capsule" >/dev/null 2>&1 &)
    echo
    echo "Restarted the capsule with the new copy."
else
    echo
    echo "Start it from your app menu (Music Capsule) or by running: music-capsule"
    echo "Then right-click it and tick \"Start when you sign in\"."
fi
