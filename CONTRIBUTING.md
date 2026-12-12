# Contributing to Music Capsule

Thanks for helping. Bug reports, reports about other music apps, ideas and pull requests are all welcome.

- **Found a bug?** Use the [bug report form](../../issues/new?template=bug_report.yml).
- **Another music app misbehaves?** Use the [music app support form](../../issues/new?template=app_support.yml).
- **Have an idea?** Use the [feature request form](../../issues/new?template=feature_request.yml).
- **Found a security problem?** Please report it privately, as [SECURITY.md](SECURITY.md) explains.

For anything bigger than a small fix, it's worth opening an issue first so we can agree on the approach before you spend time on it.

## Building

All you need is Windows. Double-click `build.bat`, or run it from a command prompt in the repo folder. It uses the .NET Framework C# compiler that ships inside Windows and writes `MusicCapsule.exe` next to itself. A note saying the compiler "only supports language versions up to C# 5" is expected.

The **Build** check on GitHub runs the same `build.bat` on every push and pull request.

## Rules for the code

- **It must stay C# 5.** The compiler built into Windows stops there, so no `$"..."` strings, `?.`, `nameof`, expression-bodied members (`int X => 1;`), `out var` or tuples. Ordinary lambdas are fine.
- **No NuGet packages and no project file.** Everything has to build with `build.bat` on a stock Windows install. New Windows APIs go in through P/Invoke (see `src/Native.cs`) or the WinRT metadata that `build.bat` already references.
- **Match the code around you:** four-space indents, braces on their own lines, and comments that explain why in plain English.
- **No network access.** The capsule never connects to the internet or to a music account, and the README promises that.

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
| `.github/workflows/build.yml` | The Build check, and attaching the exe to releases |

## Testing your change

Start your build from File Explorer (double-click it). Some terminals and editors installed from the Microsoft Store run the programs you start inside their own app container: Windows then quietly redirects the capsule's settings and logs into that app's private storage, and closes the capsule whenever that app updates.

Depending on what you changed, please try:

- Spotify, and another app such as YouTube in a browser
- 100% and 150% display scaling (Settings > System > Display > Scale)
- two displays, including dragging the capsule between them
- a light and a dark background behind the capsule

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

## Screenshots

Ordinary screenshots can't see the capsule, so use the script:

```powershell
powershell -ExecutionPolicy Bypass -File tools\take-screenshots.ps1
```

It switches the capsule to the demo song, shows a colourful backdrop behind it at the top of the screen for about 20 seconds, saves the pictures in `docs/images` and switches back. It checks that only its backdrop is behind the capsule and refuses to save a picture otherwise, so nothing else on your screen ends up in one.

## Making a release

For maintainers:

1. Change `Version` in `src/Program.cs` (for example to `1.1.0`), commit and push.
2. Publish a release with a matching tag:

   ```powershell
   gh release create v1.1.0 --title "Music Capsule 1.1.0" --notes "What changed..."
   ```

3. The Build workflow builds that release's source and attaches `MusicCapsule.exe` and `MusicCapsule.exe.sha256` to the release within a few minutes.
