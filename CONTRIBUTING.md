# Contributing to Music Capsule

Thanks for helping. Bug reports, reports about other music apps, ideas and pull requests are all welcome.

- **Found a bug?** Use the [bug report form](../../issues/new?template=bug_report.yml).
- **Another music app misbehaves?** Use the [music app support form](../../issues/new?template=app_support.yml).
- **Have an idea?** Use the [feature request form](../../issues/new?template=feature_request.yml).
- **Found a security problem?** Please report it privately, as [SECURITY.md](SECURITY.md) explains.

For anything bigger than a small fix, it's worth opening an issue first so we can agree on the approach before you spend time on it.

There are two versions: the Windows one in `src` (C# and WPF) and the Linux one in `linux` (Python and GTK 3). They're separate programs that look and behave the same, so a change to how the capsule behaves usually belongs in both. If you can only test one, say so in your pull request.

## Building

**Windows:** all you need is Windows. Double-click `build.bat`, or run it from a command prompt in the repo folder. It uses the .NET Framework C# compiler that ships inside Windows and writes `MusicCapsule.exe` next to itself. A note saying the compiler "only supports language versions up to C# 5" is expected.

**Linux:** there's nothing to build. Run `python3 linux/music-capsule` from the repo folder (quit any installed copy first with `music-capsule --quit`). It needs Python's GTK 3 bindings, which [linux/README.md](linux/README.md#requirements) explains how to get.

The **Build** check on GitHub runs `build.bat` on Windows, and the Linux tests on Ubuntu, on every push and pull request.

## Rules for the code

For both versions:

- **Match the code around you:** four-space indents, and comments that explain why in plain English.
- **No network access.** The capsule never connects to the internet or to a music account, and the README promises that. The one exception is the Linux version's `FetchCoverArt` setting, which is off unless you turn it on.

For Windows:

- **It must stay C# 5.** The compiler built into Windows stops there, so no `$"..."` strings, `?.`, `nameof`, expression-bodied members (`int X => 1;`), `out var` or tuples. Ordinary lambdas are fine.
- **No NuGet packages and no project file.** Everything has to build with `build.bat` on a stock Windows install. New Windows APIs go in through P/Invoke (see `src/Native.cs`) or the WinRT metadata that `build.bat` already references.
- Braces go on their own lines.

For Linux:

- **Python 3.8 or later**, so it runs on older long-term-support distributions too: no `match`, and no `X | None` in type hints.
- **Nothing from pip.** Only what desktop distributions ship: Python's standard library, PyGObject (GTK 3, Gio, Pango, GdkPixbuf) and pycairo. gtk-layer-shell, AppIndicator and `pactl` are welcome, but the capsule must keep working without them.
- **Keep GTK out of the early imports.** `backend.py` has to choose X11 or Wayland before GTK loads, so the `music-capsule` launcher and the modules it imports first (`backend`, `remote`, `settings`, `log`, `paths`) mustn't import `Gtk` or `Gdk`.
- Logic that doesn't need GTK (choosing a player, timing, parsing) goes in `state.py`, `motion.py` or `volume.py`, with tests in `linux/tests/test_logic.py`. Working out where the displays are is tested in `linux/tests/test_placement.py`, with made-up displays.

## How the code is laid out

| Path | What it does |
| --- | --- |
| `src/Program.cs` | Entry point, the `Settings` people can change, the version number, and logging |
| `src/TrayApp.cs` | Tray icon and menu, the hotkey, Start with Windows, and the troubleshooting events |
| `src/Overlay.cs` | The capsule window: expanding and collapsing, hover, dragging, placement on displays |
| `src/Overlay.Build.cs` | Builds the capsule's layers and controls (there's no XAML) |
| `src/Controls.cs` | Glass buttons, sliders, the equaliser, icons and colours |
| `src/Lens.cs` | Copies the screen behind the capsule on a background thread and draws the lens effect |
| `src/Media.cs` | Track info and playback commands through Windows' media controls, plus the demo song |
| `src/SpotifyUi.cs` | Smart Shuffle, through Spotify's accessibility interface |
| `src/AppVolume.cs` | The playing app's entry in the Windows volume mixer (Core Audio) |
| `src/Native.cs` | Windows API declarations and display helpers |
| `src/app.manifest` | Per-monitor DPI awareness |
| `src/app.ico` | The exe's icon, drawn by `tools/make-icon.ps1` |
| `tools/take-screenshots.ps1` | Takes the README screenshots and the social preview |
| `linux/music-capsule` | The Linux launcher: starts the capsule, or passes options to the running one |
| `linux/install.sh` | Installs (and uninstalls) the Linux version in your home folder |
| `linux/musiccapsule/app.py` | The running app: menus, tray icon, Start when you sign in, command-line options and the notes in `events.log` |
| `linux/musiccapsule/capsule.py` | The capsule window: drawing, expanding and collapsing, hover, the controls, dragging and placement |
| `linux/musiccapsule/paint.py` | The glass, icons, text and cover art, drawn with cairo |
| `linux/musiccapsule/mpris.py` | Track info and playback commands through MPRIS, plus the demo song |
| `linux/musiccapsule/volume.py` | The playing app's stream in the sound mixer, through `pactl` |
| `linux/musiccapsule/placement.py`, `backend.py` | X11 windows, Wayland layer-shell surfaces, and choosing between them |
| `linux/musiccapsule/state.py`, `motion.py` | What's playing, which app to follow, and the springs and easing (no GTK) |
| `linux/musiccapsule/settings.py` | The settings people can change, and reading `settings.ini` |
| `linux/musiccapsule/tray.py`, `autostart.py`, `remote.py`, `log.py`, `paths.py` | The tray icon and menu, the autostart entry, talking to a running capsule, logging, and where files go |
| `linux/tests` | Tests for the logic, a pretend MPRIS player and the smoke test the Build check runs |
| `.github/workflows/build.yml` | The Build check, and attaching the exe and the Linux download to releases |

## Testing your change

Start your build from File Explorer (double-click it). Some terminals and editors installed from the Microsoft Store run the programs you start inside their own app container: Windows then quietly redirects the capsule's settings and logs into that app's private storage, and closes the capsule whenever that app updates.

Depending on what you changed, please try:

- Spotify, and another app such as YouTube in a browser
- 100% and 150% display scaling (Settings > System > Display > Scale)
- two displays, including dragging the capsule between them
- a light and a dark background behind the capsule

On Linux, run the tests from the repo folder:

```sh
python3 -m unittest discover -s linux/tests
```

and, if you have `xvfb-run` and `dbus-run-session`, the smoke test the Build check runs, which starts the real capsule against a pretend music app on a virtual display. It ignores your desktop's own display and scaling, so it's fine to run from a terminal on your desktop:

```sh
dbus-run-session -- xvfb-run -a -s "-screen 0 1920x1080x24" bash linux/tests/smoke.sh
```

Then try your change on a real desktop. Say which one in your pull request: GNOME and KDE Plasma, on X11 and Wayland, behave differently enough to matter.

## Troubleshooting hooks

The capsule listens for a few named events, which you can trigger from PowerShell while it runs:

```powershell
[System.Threading.EventWaitHandle]::OpenExisting("Local\MusicCapsule.Snapshot").Set()
```

| Event | What it does |
| --- | --- |
| `Local\MusicCapsule.Snapshot` | Saves `%TEMP%\MusicCapsule-snapshot.png` (the capsule over whatever is behind it) and a `.txt` with its geometry, timings, app ID and volume |
| `Local\MusicCapsule.Peek` | Expands the capsule for six seconds |
| `Local\MusicCapsule.Demo` | Shows a made-up demo song instead of your music, for a minute or until `DemoEnd` |
| `Local\MusicCapsule.DemoEnd` | Goes back to your real music |

Logs are in `%LOCALAPPDATA%\MusicCapsule`: `events.log` (starts, exits and why), `errors.log` and `heartbeat.txt`.

On Linux the same hooks are options of the `music-capsule` command (`--snapshot`, `--peek`, `--demo` and `--demo-end`), passed to the running capsule over D-Bus. Its logs are in `~/.local/state/music-capsule`.

## Screenshots

Ordinary screenshots can't see the capsule, so use the script:

```powershell
powershell -ExecutionPolicy Bypass -File tools\take-screenshots.ps1
```

It switches the capsule to the demo song, shows a colourful backdrop behind it at the top of the screen for about 20 seconds, saves the pictures in `docs/images` and switches back. It checks that only its backdrop is behind the capsule and refuses to save a picture otherwise, so nothing else on your screen ends up in one.

## Making a release

For maintainers:

1. Change `Version` in `src/Program.cs` and `VERSION` in `linux/musiccapsule/__init__.py` (for example to `1.1.0`), commit and push. The Build check fails if the two don't match.
2. Publish a release with a matching tag:

   ```powershell
   gh release create v1.1.0 --title "Music Capsule 1.1.0" --notes "What changed..."
   ```

3. The Build workflow builds that release's source and attaches `MusicCapsule.exe`, `music-capsule-linux.tar.gz` and their `.sha256` files to the release within a few minutes.
