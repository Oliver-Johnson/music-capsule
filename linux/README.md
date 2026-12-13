# Music Capsule for Linux

The same glass capsule as the Windows version: it floats at the top of your screen, shows what's playing and expands into a full player when you rest the mouse on it. It works with Spotify and any other app that offers MPRIS, the standard Linux interface for media controls (browsers, VLC, Rhythmbox, Elisa, Strawberry and many more).

> **This is a new port.** It's been tried on Hyprland and, in a virtual machine, on Ubuntu's GNOME, but not yet on other desktops: see [What's been tested](#whats-been-tested). If something looks or behaves wrong on yours, please [report it](https://github.com/Oliver-Johnson/music-capsule/issues/new?template=bug_report.yml) and say which distribution and desktop you use.

## How it differs from the Windows version

- **The glass is smoked, not bent.** On Windows the capsule copies the screen behind it and bends that copy like a lens. Linux desktops don't let an app quietly copy the screen behind its own window (Wayland doesn't allow it at all), so here it's tinted, frosted-looking glass with the same rims and sheen. A side effect: the capsule shows up in screenshots and screen shares, which the Windows one doesn't.
- **The show/hide shortcut is set in your desktop's settings.** Wayland doesn't let apps grab keys for themselves, so instead you bind `music-capsule --toggle` to a shortcut (see [Keyboard shortcut](#keyboard-shortcut)).
- **No Smart Shuffle.** MPRIS only knows shuffle on and off.
- **Spotify's cover art is off at first.** Spotify on Linux gives its cover art as a web address instead of a file, so showing it means downloading it, and the capsule makes no network connections unless you say so. Turn on `FetchCoverArt` in [Settings](#settings) to see Spotify's covers. Covers from browsers and most other players always show.
- **Opening the app works with more apps**: any app that tells MPRIS it can bring its window forward.

## Requirements

- **A Linux desktop**, on X11 or Wayland. GNOME and KDE Plasma are the main targets; Cinnamon, Xfce, MATE, Sway, Hyprland and others should work too.
- **Python 3.8 or later with GTK 3.** Most desktop distributions install these already, but not always every piece: a fresh Ubuntu 26.04 has no `python3-gi-cairo`, for one. The installer checks and tells you if something's missing. To install them:

  | Distribution | Command |
  | --- | --- |
  | Ubuntu, Debian, Mint | `sudo apt install python3-gi python3-gi-cairo gir1.2-gtk-3.0` |
  | Fedora | `sudo dnf install python3-gobject gtk3` |
  | Arch, Manjaro | `sudo pacman -S python-gobject python-cairo gtk3` |
  | openSUSE | `sudo zypper install python3-gobject-Gdk python3-gobject-cairo typelib-1_0-Gtk-3_0` |

- **Optional extras.** The installer tells you if any are missing:
  - `pactl`, for the volume slider. Not always installed (a fresh Ubuntu 26.04 doesn't have it): it's in `pulseaudio-utils` on Ubuntu and Debian, `pulseaudio-utils` on Fedora and `libpulse` on Arch, and works with PipeWire too.
  - **gtk-layer-shell**, so the capsule can stay on top on Wayland desktops other than GNOME (`gir1.2-gtklayershell-0.1` on Ubuntu and Debian, `gtk-layer-shell` on Fedora and Arch). Without it, it runs through XWayland.
  - **AppIndicator**, for the tray icon (`gir1.2-ayatanaappindicator3-0.1` on Ubuntu and Debian, `libayatana-appindicator-gtk3` on Fedora and Arch). On GNOME the icon also needs the *AppIndicator and KStatusNotifierItem Support* extension, which Ubuntu turns on by default. Without a tray icon, right-click the capsule for the same menu.

Nothing needs compiling, and it doesn't need root.

## Install

### Option 1: download it

1. Download `music-capsule-linux.tar.gz` from the [latest release](https://github.com/Oliver-Johnson/music-capsule/releases/latest).
2. In a terminal, in the folder you saved it to:

   ```sh
   tar -xzf music-capsule-linux.tar.gz
   ./music-capsule-linux/install.sh
   ```

3. Start **Music Capsule** from your app menu, or run `music-capsule`.
4. Right-click the capsule (or its tray icon) and tick **Start when you sign in**.

Each release also has a `music-capsule-linux.tar.gz.sha256` file. To check your download, put it next to the download and run `sha256sum -c music-capsule-linux.tar.gz.sha256`.

### Option 2: from a clone of the repo

```sh
git clone https://github.com/Oliver-Johnson/music-capsule.git
./music-capsule/linux/install.sh
```

Then follow steps 3 and 4 above. You can also run it straight from the clone without installing, with `python3 music-capsule/linux/music-capsule`.

### What the installer does

Everything goes in your home folder, so no `sudo`:

- the program in `~/.local/share/music-capsule`
- the `music-capsule` command in `~/.local/bin`
- a menu entry and an icon in `~/.local/share/applications` and `~/.local/share/icons`

To update, run the newer copy's `install.sh`. If the capsule is running, it's restarted with the new copy.

## Using it

The capsule appears at the top centre of your main display (below any top panel) once a music app is open.

- **Rest the mouse** on it to expand it. Hovering over the play/pause button doesn't expand it, so you can click it straight away.
- **Drag** it to move it. Drop it near the top centre of a display and it glides into place. In the lower half of a display it opens upwards. It remembers where you left it.
- **Scroll** over it to change the playing app's volume.
- **Click the cover art** (or the arrow in the corner) to bring the music app's window forward, if the app allows it.
- **Right-click** it, or click the tray icon, for: Show capsule, Move back to top centre, Start when you sign in and Quit.

### Keyboard shortcut

To get the Windows version's **Super+Alt+S** (or any other keys), add a custom shortcut that runs `music-capsule --toggle`:

- **GNOME:** Settings > Keyboard > View and Customise Shortcuts > Custom Shortcuts > **+**. Name it Music Capsule, enter `music-capsule --toggle` as the command and press the keys you want.
- **KDE Plasma:** System Settings > Keyboard > Shortcuts > Add New > Command or Script, enter `music-capsule --toggle`, then pick the keys.
- **Other desktops:** look for custom or application shortcuts in the keyboard settings.

If your desktop can't find the command, use its full path: `~/.local/bin/music-capsule --toggle` (with your home folder written out in full).

### Commands

`music-capsule --help` lists them all:

| Command | What it does |
| --- | --- |
| `music-capsule` | Starts the capsule (does nothing if it's running) |
| `music-capsule --toggle` | Shows or hides it |
| `music-capsule --show` / `--hide` | Shows or hides it |
| `music-capsule --peek` | Expands it for a few seconds |
| `music-capsule --reset-position` | Moves it back to the top centre of its display |
| `music-capsule --snapshot` | Saves a picture of it and a `.txt` of what it's doing (see [Troubleshooting](#troubleshooting)) |
| `music-capsule --demo` / `--demo-end` | Shows a made-up demo song instead of your music |
| `music-capsule --quit` | Closes it |

## Desktops

| Desktop | How the capsule works there |
| --- | --- |
| **X11**, any desktop | An always-on-top window on every workspace. Hides when a full-screen window is on its display. |
| **KDE Plasma, Sway, Hyprland and other Wayland desktops** | A layer-shell surface, the same kind panels and docks use (needs gtk-layer-shell). Full-screen windows cover it by themselves. |
| **GNOME on Wayland** | GNOME doesn't let Wayland apps put themselves on top, so the capsule runs through XWayland as a dock window. GNOME keeps it above other windows on every workspace, and puts full-screen windows over it by itself. |

On the layer-shell desktops, the capsule's surface covers the display (apart from panels), and the capsule is drawn at its place inside it. Only the glass takes the mouse, so clicks anywhere else go through to the windows underneath. Dragging the capsule just draws it somewhere else, so it follows the mouse even where the desktop animates surfaces that move (Hyprland does by default).

**Dragging onto another display:** on the layer-shell desktops, the capsule disappears while the mouse crosses to the other display and appears where you let go. During a drag it can only be drawn on the display it started on. On X11 and GNOME the capsule is a window that moves with the mouse, so it should stay visible the whole way (not tried yet).

If the capsule ends up somewhere odd, try `X11WindowType = popup` or `WaylandMode = x11` in [Settings](#settings).

## What's been tested

The Linux version is new, and this is all the testing it's had so far:

| Where | What was tried | Result |
| --- | --- | --- |
| **Hyprland on Arch** (Wayland, layer-shell): a laptop at 150% and a rotated second display at 200% | By hand: Spotify's app and its web player in Chrome, the playback buttons, shuffle and repeat, seeking, volume, hovering, dragging, dragging between displays, the menu | Works |
| **Ubuntu 26.04, GNOME 50 on Wayland**, in a virtual machine | Installing with `install.sh`, starting, following a music app, expanding, the tray icon, staying above other windows, every workspace, going under full-screen windows | Works. The mouse couldn't be used in the virtual machine, so clicking, hovering and dragging weren't tried. |
| **A virtual X11 display** (the automatic tests, on Ubuntu) | Following a pretend music app, the demo song, hiding and showing, quitting | Run on every change |

**Not tried yet:** KDE Plasma, Sway and other layer-shell desktops besides Hyprland; real X11 sessions (Xfce, Cinnamon, MATE, or GNOME and Plasma on X11); clicking, hovering and dragging on GNOME; display scaling and two displays on GNOME; distributions other than Arch and Ubuntu. The capsule only relies on what those desktops document, so they should work, but if something's wrong on yours, please [report it](https://github.com/Oliver-Johnson/music-capsule/issues/new?template=bug_report.yml) and say which distribution and desktop you use.

## Music apps

Any app that offers MPRIS works. A quick check: if your desktop's own media controls show the song (GNOME's in the notification list, KDE's Media Player widget in the system tray), the capsule can show it too.

| | Spotify | Other apps |
| --- | --- | --- |
| Song and artist | Yes | Yes |
| Cover art | With `FetchCoverArt` on | If the app gives it as a file (browsers and most players do) |
| Play/pause, previous and next | Yes | If the app allows it |
| Progress bar and seeking | Yes | If the app reports the position |
| Shuffle and repeat | If your Spotify version supports them through MPRIS | If the app supports them |
| Smart Shuffle | No | No |
| Volume | If Spotify has its own stream in the sound mixer | The same. For a browser that's the whole browser, so every tab. |
| Opening the app from the capsule | If the app allows it | If the app allows it |

Controls an app doesn't support are greyed out.

**Which app it follows** works as on Windows: Spotify is preferred. The capsule sticks with it while it's paused, but if another app starts playing in the meantime, it shows that one until it stops. To prefer another app, set `PreferredApp` to part of its name; run `music-capsule --snapshot` while it plays, and the `players=` line of the `.txt` file lists the names to choose from.

## Settings

Put the settings you want to change in `~/.config/music-capsule/settings.ini`, then quit and restart the capsule:

```ini
[capsule]
PreferredApp = vlc
FetchCoverArt = true
TopOffset = 40
```

- **PreferredApp / FollowOtherApps:** which app to follow, and whether to show other apps while they play.
- **ExpandOnTrackChange / TrackChangeShowMs:** the pop-open when the song changes.
- **HoverExpandDelayMs / CollapseDelayMs:** how quickly it opens and closes.
- **HideWhenNoMedia / HideDuringFullScreen:** when it hides itself. On GNOME and the layer-shell desktops, full-screen windows cover the capsule by themselves; on GNOME, `HideDuringFullScreen = false` keeps it above them instead.
- **TopOffset:** the gap between the top of the screen (or the panel) and the capsule.
- **GlassOpacity:** how see-through the glass is, from 0 (clear) to 1 (solid). The default is 0.74.
- **FetchCoverArt:** download Spotify's cover art (see [Privacy](#privacy)). Off by default.
- **X11WindowType:** `dock` (default) or `popup`, for window managers that put the capsule somewhere odd.
- **WaylandMode:** `auto` (default) or `x11` to run through XWayland even where layer-shell works.

`linux/musiccapsule/settings.py` in the repo explains each one in more detail. Problems in the file (a misspelt name, say) are noted in `events.log`.

## Privacy

The capsule makes no network connections, unless you turn on `FetchCoverArt`. Then it downloads each Spotify cover from the address Spotify gives (on Spotify's own image server), and only that. It never signs in to any music account.

It reads what's playing through MPRIS on your session's D-Bus, the same source as your desktop's media controls, and changes the playing app's volume with `pactl`. [SECURITY.md](https://github.com/Oliver-Johnson/music-capsule/blob/main/SECURITY.md#on-linux) lists everything it does on your computer.

Its files:

- settings in `~/.config/music-capsule/settings.ini` (only if you make one)
- logs and its saved position in `~/.local/state/music-capsule`
- with Start when you sign in ticked, `~/.config/autostart/io.github.Oliver_Johnson.MusicCapsule.desktop`

## Troubleshooting

Problems are logged to `~/.local/state/music-capsule/errors.log` instead of popping up. `events.log` next to it notes each start and quit and why (including signing out, sleep and wake), and `heartbeat.txt` holds the last time it was seen running.

- **It doesn't appear.** Check your desktop's media controls show the song. Then run `music-capsule` in a terminal: any problem starting is printed there.
- **It doesn't start when you sign in.** Check Start when you sign in is ticked, and that `~/.config/autostart/io.github.Oliver_Johnson.MusicCapsule.desktop` exists. Some desktops also list it in their own startup settings (GNOME Tweaks > Startup Applications, KDE's System Settings > Autostart), where it can be switched off.
- **There's no tray icon.** See the AppIndicator note under [Requirements](#requirements).
- **The volume slider is greyed out.** Either `pactl` isn't installed, or the app has no sound stream of its own right now (for example, when Spotify is playing on another device).
- **Taking a picture of it.** Ordinary screenshots work on Linux. `music-capsule --snapshot` saves `music-capsule-snapshot.png` in your temp folder (usually `/tmp`), showing just the capsule on a transparent background, and a `.txt` file next to it with its position and the playing app's name. That `.txt` is useful in bug reports.

## Uninstall

```sh
~/.local/share/music-capsule/install.sh --uninstall
```

This closes the capsule and removes the program, the command, the menu entry and the autostart entry. Your settings and logs stay in `~/.config/music-capsule` and `~/.local/state/music-capsule`; delete those folders too if you like.

## How it's built

Python 3 and GTK 3, drawn with cairo, with nothing to compile. It talks to music apps over D-Bus with GLib's Gio, and uses gtk-layer-shell on Wayland when it's there. The code is in `linux/musiccapsule`; [CONTRIBUTING.md](https://github.com/Oliver-Johnson/music-capsule/blob/main/CONTRIBUTING.md) explains what each file does.
