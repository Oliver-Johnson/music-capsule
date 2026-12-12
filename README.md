# Music Capsule

A small liquid-glass capsule that floats at the top of your screen and controls your music on Windows. It's built around Spotify, and also works with other music apps, such as Apple Music or YouTube in a browser (see [Spotify and other apps](#spotify-and-other-apps)).

Collapsed, it shows the cover art, song, artist, a little bouncing equaliser and a play/pause button. Rest the mouse on it and it expands into a full player. The glass bends whatever is behind it at the edges, like a thick lens.

> There's no screenshot here because the capsule hides itself from screen capture (see [The glass](#the-glass)). It's still on your screen, just not in screenshots.

## Features

- **Progress bar:** drag it to jump to any point in the song.
- **Previous, play/pause, next, shuffle and repeat.** Buttons show their new state the moment you click, without waiting for the app to catch up. With Spotify, shuffle cycles off, shuffle and Smart Shuffle (a small star appears on the icon), the same as Spotify's own button. Repeat cycles off, whole playlist, this song.
- **Volume:** the playing app's own entry in the Windows volume mixer, so it doesn't touch your other sounds. The speaker icon mutes it. Scrolling over the capsule changes it too.
- **Open Spotify:** click the cover art or the arrow in the corner.
- **Pops open** for a few seconds when the song changes, then shrinks back.
- **Adapts to the background:** the text turns dark over bright backgrounds and white over dark ones, and the glass picks up a tint from the album art.
- **Stays out of the way:** it hides while something is full screen on the same display (a slideshow, a video, a game) and when no music app is open. Clicking it never takes focus from the app you're in.

## Requirements

- **Windows 10 version 2004 or later, or Windows 11.** Developed and tested on Windows 11.
- **.NET Framework 4.8**, which is already part of Windows 10 (May 2019 Update and later) and Windows 11.
- **A music app.** The Spotify desktop app (from the Microsoft Store or spotify.com) gets every feature. Any other app that shows up in Windows' media controls works too, with a few features missing (see [Spotify and other apps](#spotify-and-other-apps)).

Nothing else: no Spotify login, no developer tools to install.

## Install

### Download

1. Download `MusicCapsule.exe` from the [latest release](../../releases/latest).
2. Put it somewhere permanent, such as a folder in your Documents. "Start with Windows" points at wherever it is.
3. Double-click it. The exe isn't code-signed, so Windows SmartScreen may say "Windows protected your PC". Click **More info**, then **Run anyway**. If you'd rather not trust a downloaded exe, build it yourself instead; it takes a few seconds.

### Build from source

1. Clone the repo, or click **Code > Download ZIP**. If you download the ZIP, right-click it, choose **Properties**, tick **Unblock** and click OK before extracting.
2. Double-click `build.bat`. It uses the C# compiler that ships inside Windows, so nothing needs installing. A note saying the compiler "only supports language versions up to C# 5" is expected.
3. `MusicCapsule.exe` appears next to `build.bat`.

## Using it

Run `MusicCapsule.exe`. The capsule appears at the top centre of your main display once a music app is open, and a small capsule icon appears in the system tray (it may be under the **^** overflow arrow).

- **Win+Alt+S** hides or shows the capsule. So does left-clicking the tray icon.
- **Drag** the capsule to move it. It lifts slightly while you hold it and stretches a little as it moves. Drop it near the top centre of any display and it glides into place. In the lower half of a display it opens upwards instead of downwards. It remembers where you left it.
- **Right-click** the capsule or the tray icon for: Show capsule, Move back to top centre (of whichever display the capsule is on), Start with Windows and Exit.
- Hovering over the play/pause button doesn't expand the capsule, so you can click it straight away. Hover anywhere else to expand.

## Spotify and other apps

Music Capsule works with any app that shows up in Windows' media controls. To check an app, play something in it and open Quick Settings (**Win+A**) on Windows 11, or the volume pop-up on Windows 10. If the song appears there, the capsule can show and control it. That covers web players in Chrome, Edge and Firefox (YouTube, YouTube Music, SoundCloud and so on) and many desktop players, such as Apple Music.

| | Spotify | Other apps |
| --- | --- | --- |
| Song, artist and cover art | Yes | Yes |
| Play/pause, previous and next | Yes | If the app allows it |
| Progress bar and seeking | Yes | If the app reports the position |
| Shuffle and repeat | Yes | If the app supports them |
| Smart Shuffle | Yes | No |
| Volume | Yes | If the app has its own entry in the Windows volume mixer. For a browser that's the whole browser, so every tab. |
| Opening the app from the capsule | Yes | No |

Controls an app doesn't support are greyed out.

**Which app it follows.** Spotify is the preferred app by default. The capsule sticks with it while it's paused, but if another app starts playing in the meantime, the capsule shows that one until it stops. If you don't use Spotify at all, it follows whatever Windows says is playing.

To prefer a different app, set `PreferredApp` in [Settings](#settings) to part of that app's ID. To find the ID, play something in the app and run the snapshot command in [Troubleshooting](#troubleshooting): the `.txt` file it saves has an `app=` line. Set `FollowOtherApps` to `false` to only ever show the preferred app.

## The glass

The capsule copies whatever is behind it several times a second and bends that copy near its edges, the way a thick piece of glass does, with a faint colour fringe at the rim. The middle is lightly frosted so the text stays readable.

To copy what's behind it without copying itself, the capsule hides itself from screen capture. So **it never appears in screenshots, recordings or screen shares** (Teams, Zoom and so on). It does still show on a projector or second screen, so hide it with the hotkey when presenting. If you'd rather it showed up in screenshots, set `HideFromScreenCapture` to `false` and it uses plain smoked glass instead.

## Settings

The `Settings` section at the top of `Program.cs` has these options. Rebuild after changing anything.

- **HotkeyModifiers / HotkeyKey / HotkeyText:** the show/hide hotkey. If the hotkey is already taken by another app, the capsule tells you when it starts and you can pick another here.
- **PreferredApp / FollowOtherApps:** which app to follow, and whether to show other apps while they play. See [Spotify and other apps](#spotify-and-other-apps).
- **ExpandOnTrackChange / TrackChangeShowMs:** the pop-open when the song changes.
- **HoverExpandDelayMs / CollapseDelayMs:** how quickly it opens and closes.
- **HideWhenNoMedia / HideDuringFullScreen:** when it hides itself.
- **Refraction, RimWidth, Frost, ChromaticAberration, Saturation:** the look of the glass. `Frost = 0` gives perfectly clear glass; higher numbers make it more frosted.
- **RefreshFps:** how often the glass re-copies the background.
- **HideFromScreenCapture:** see [The glass](#the-glass).
- **TopOffset:** the gap between the top of the screen and the capsule.

## Privacy

Music Capsule makes no network connections and doesn't sign in to Spotify or any other music account. It reads what's playing from Windows' own media controls, the same source as the media panel in Quick Settings.

The screen copy behind the glass only ever lives in memory, to draw the glass. Nothing leaves your PC. Its settings are stored in the registry under `HKEY_CURRENT_USER\Software\MusicCapsule`, and its logs in `%LOCALAPPDATA%\MusicCapsule`.

## Work computers

You don't need admin rights to build, run or auto-start Music Capsule.

Some organisations' security software only lets programs run from certain folders. If it blocks the exe, copy `MusicCapsule.exe` into `C:\Program Files\MusicCapsule` (this needs admin rights once), run it from there and tick "Start with Windows" again. You'll need admin rights again each time you replace the exe, so only do this if it's actually blocked.

## Known limits

- **Smart Shuffle** isn't part of Windows' media controls, so the capsule reads and presses Spotify's own shuffle button through Windows accessibility (the interface screen readers use). This needs Spotify's window to be open, though it can sit behind other windows. If Spotify is closed to the tray, or set to a language other than English, the shuffle button just turns plain shuffle on and off. While Spotify still has its one-off "Smart Shuffle is new" pop-up to show, its button opens a small menu instead, and the capsule picks Smart Shuffle from that menu, so you may see it flash open once.
- It can't like songs or show your queue. That would need a connection to your music account (for Spotify, the Spotify Web API), which this deliberately avoids.
- The volume slider is the app's slider in the Windows volume mixer, not the one inside the app. The two multiply together.
- The glass refreshes about 12 times a second, dropping to 4 when nothing behind it is changing. A video playing behind the capsule looks a little choppy through the glass.
- While music plays it uses well under 1% of the CPU (about 0.3% on a typical laptop), mostly for the equaliser animation and the glass. Task Manager shows around 200 MB of memory, most of it the WPF framework that draws the window.

## Troubleshooting

Problems are logged to `%LOCALAPPDATA%\MusicCapsule\errors.log` instead of popping up.

If the capsule and its tray icon ever disappear, look in the same folder:

- **`events.log`** notes each start and exit and why, including crashes, sleep and wake. A last entry with no "exited" or "crashed" line after it means something outside the app ended it. "Asked to close by an app update or installer" means another program closed it while Windows kept running (see below).
- **`heartbeat.txt`** holds the last time it was seen running. It's updated every 10 minutes.

"Start with Windows" puts a "Music Capsule" shortcut in your Startup folder (type `shell:startup` in the Run box to see it). It only takes effect when you sign in. Locking your PC, sleeping and waking don't count, so if it stops mid-session, start `MusicCapsule.exe` again by hand.

Start the capsule from File Explorer, the Start menu or the Startup shortcut, not from a terminal inside another app. Windows treats a program started from inside a Microsoft Store (MSIX) app as part of that app. Its registry settings and logs then go into that app's private storage, where Windows' own startup never sees them, and it's closed whenever that app updates.

Because the capsule hides from screen capture, it can save a picture of itself instead. With it running, run this in PowerShell:

```powershell
[System.Threading.EventWaitHandle]::OpenExisting("Local\MusicCapsule.Snapshot").Set()
```

That saves `%TEMP%\MusicCapsule-snapshot.png` (the capsule over whatever is behind it) and a `.txt` file next to it with position and timing figures and the playing app's ID.

### Reporting a bug

[Open an issue](../../issues/new) with your Windows version, your display scaling, what you did and what happened. The last few lines of `events.log` and `errors.log` help a lot. Have a quick look before pasting them: file paths in them can include your Windows user name.

## Uninstall

1. Right-click the capsule or the tray icon and untick **Start with Windows**. This removes the Startup shortcut.
2. Choose **Exit**.
3. Delete `MusicCapsule.exe` (or its folder).
4. To remove its logs and saved position too, delete `%LOCALAPPDATA%\MusicCapsule` and run this in PowerShell:

   ```powershell
   Remove-Item -Recurse "HKCU:\Software\MusicCapsule"
   ```

## How it's built

It's a WPF app written entirely in code (no XAML), with a WinForms tray icon, targeting .NET Framework 4.8 so it can be built by the compiler that comes with Windows.

| File | What it does |
| --- | --- |
| `Program.cs` | Entry point, the `Settings` you can change, and logging |
| `TrayApp.cs` | Tray icon and menu, the hotkey, Start with Windows |
| `Overlay.cs` | The capsule window: expanding and collapsing, hover, dragging, placement on displays |
| `Overlay.Build.cs` | Builds the capsule's layers and controls |
| `Controls.cs` | Glass buttons, sliders, the equaliser, icons and colours |
| `Lens.cs` | Copies the screen behind the capsule and draws the lens effect (blur, edge bending, colour fringe) |
| `Media.cs` | Track info and playback commands through Windows' media controls |
| `SpotifyUi.cs` | Smart Shuffle, through Spotify's accessibility interface |
| `AppVolume.cs` | The playing app's entry in the Windows volume mixer |
| `Native.cs` | Windows API declarations and display helpers |
| `app.manifest` | Turns on per-monitor DPI awareness so it stays sharp at any scaling |
| `build.bat` | Builds `MusicCapsule.exe` |

## Contributing

Issues and pull requests are welcome. Two things to know before changing code:

- **The code must stay C# 5.** The compiler built into Windows stops there, so no `$"..."` strings, `?.`, `nameof`, expression-bodied members (`int X => 1;`) or `out var`. Ordinary lambdas are fine.
- **No NuGet packages or project file.** Everything has to build with `build.bat` on a stock Windows install.

If you change anything about placement or sizing, please test at 100% and 150% display scaling, and with two displays if you can.

## Licence

[MIT](LICENSE). Not affiliated with or endorsed by Spotify. Spotify is a trademark of Spotify AB.
