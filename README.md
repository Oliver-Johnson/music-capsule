# Music Capsule

[![Build](https://github.com/Oliver-Johnson/music-capsule/actions/workflows/build.yml/badge.svg)](https://github.com/Oliver-Johnson/music-capsule/actions/workflows/build.yml)

A small liquid-glass capsule that floats at the top of your screen and controls your music on Windows. It's built around Spotify, and also works with other music apps, such as Apple Music or YouTube in a browser (see [Spotify and other apps](#spotify-and-other-apps)).

<p align="center">
  <img src="docs/images/expanded-dark.png" width="460" alt="The expanded capsule over a colourful background: cover art, song, artist and album, a progress bar, shuffle, previous, pause, next and repeat buttons, and a volume slider">
</p>

Collapsed, it shows the cover art, song, artist, a little bouncing equaliser and a play/pause button. Rest the mouse on it and it expands into the full player above. The glass bends whatever is behind it at the edges, like a thick lens.

<p align="center">
  <img src="docs/images/collapsed-dark.png" width="400" alt="The collapsed capsule over a dark background, with white text">
  <img src="docs/images/collapsed-light.png" width="400" alt="The collapsed capsule over a light background, with dark text">
</p>

**[Download the latest release](../../releases/latest)**, or [build it yourself](#option-2-build-it-yourself-with-buildbat) in a few seconds.

**On Linux?** There's a Linux version too, in the [linux](linux) folder. It's new, so it hasn't been tried on many desktops yet. [linux/README.md](linux/README.md) explains how to install it and how it differs. The rest of this page is about Windows.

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

There are two ways to get `MusicCapsule.exe`. They give you exactly the same program, so pick whichever you prefer.

### Option 1: download the exe

1. Download `MusicCapsule.exe` from the [latest release](../../releases/latest).
2. **Give it a permanent home.** Press **Win+R**, paste `%LOCALAPPDATA%\Programs` and press Enter. Create a folder called `MusicCapsule` there and move `MusicCapsule.exe` into it. [Where to keep it](#where-to-keep-it) explains why this matters.
3. **Unblock it.** Right-click `MusicCapsule.exe`, choose **Properties**, tick **Unblock** near the bottom (if it's there) and click **OK**. Otherwise Windows may ask for confirmation every time it starts with Windows.
4. **Run it** by double-clicking it. The first time, Windows SmartScreen may say "Windows protected your PC", because the exe isn't code-signed. Click **More info**, then **Run anyway**.
5. **Turn on Start with Windows:** right-click the capsule or its tray icon and tick **Start with Windows**.

If you prefer PowerShell, this does steps 2 and 3 (change the first path if your browser saves downloads somewhere else) and opens the folder, ready for step 4:

```powershell
$dir = "$env:LOCALAPPDATA\Programs\MusicCapsule"
New-Item -ItemType Directory -Force $dir | Out-Null
Move-Item "$env:USERPROFILE\Downloads\MusicCapsule.exe" $dir -Force
Unblock-File "$dir\MusicCapsule.exe"
explorer.exe $dir
```

Each release also has a `MusicCapsule.exe.sha256` file, if you'd like to [check your download](SECURITY.md#checking-a-download).

### Option 2: build it yourself with build.bat

1. Clone the repo, or click **Code > Download ZIP**. If you download the ZIP, right-click it, choose **Properties**, tick **Unblock** and click OK before extracting.
2. Double-click `build.bat`. It uses the C# compiler that ships inside Windows, so nothing needs installing. A note saying the compiler "only supports language versions up to C# 5" is expected.
3. `MusicCapsule.exe` appears next to `build.bat`. Either move it into `%LOCALAPPDATA%\Programs\MusicCapsule` as in option 1, or keep the whole folder somewhere permanent and run it from there. Then follow steps 4 and 5 above. A file you built yourself doesn't need unblocking.

### Where to keep it

"Start with Windows" puts a shortcut in your Startup folder that points at the exe **wherever it is when you tick the box**. If the exe later moves or disappears, the capsule won't start when you sign in. So:

- **Good places:** `%LOCALAPPDATA%\Programs\MusicCapsule` (the usual place for apps you install just for yourself, with no admin rights needed), or any other folder you won't move or tidy away.
- **Avoid:** your Downloads folder or the Desktop (easy to clean up by accident), running it straight from inside a ZIP file (Windows runs a temporary copy), and folders that OneDrive syncs (OneDrive can turn files into online-only placeholders).
- **Moving it later:** move the exe, then start it once from its new place. It points the Startup shortcut at the new location by itself.
- **To find it in the Start menu,** right-click the exe and choose **Pin to Start**.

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

Controls an app doesn't support are greyed out. If an app doesn't behave, please [tell us about it](../../issues/new?template=app_support.yml).

**Which app it follows.** Spotify is the preferred app by default. The capsule sticks with it while it's paused, but if another app starts playing in the meantime, the capsule shows that one until it stops. If you don't use Spotify at all, it follows whatever Windows says is playing.

To prefer a different app, set `PreferredApp` in [Settings](#settings) to part of that app's ID. To find the ID, play something in the app and run the snapshot command in [Troubleshooting](#troubleshooting): the `.txt` file it saves has an `app=` line. Set `FollowOtherApps` to `false` to only ever show the preferred app.

## The glass

The capsule copies whatever is behind it several times a second and bends that copy near its edges, the way a thick piece of glass does, with a faint colour fringe at the rim. The middle is lightly frosted so the text stays readable, and the text switches between white and dark to suit the background:

<p align="center">
  <img src="docs/images/expanded-light.png" width="460" alt="The expanded capsule over a light pastel background, with dark text">
</p>

To copy what's behind it without copying itself, the capsule hides itself from screen capture. So **it never appears in screenshots, recordings or screen shares** (Teams, Zoom and so on). It does still show on a projector or second screen, so hide it with the hotkey when presenting. If you'd rather it showed up in screenshots, set `HideFromScreenCapture` to `false` and it uses plain smoked glass instead.

The pictures on this page were taken with `tools/take-screenshots.ps1`, which uses the capsule's own snapshot feature and a made-up demo song.

## Settings

The `Settings` section at the top of `src/Program.cs` has these options. Rebuild after changing anything.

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

The screen copy behind the glass only ever lives in memory, to draw the glass. Nothing leaves your PC. Its settings are stored in the registry under `HKEY_CURRENT_USER\Software\MusicCapsule`, and its logs in `%LOCALAPPDATA%\MusicCapsule`. [SECURITY.md](SECURITY.md) lists everything it does on your PC.

## Work computers

You don't need admin rights to install, run or auto-start Music Capsule.

Some organisations' security software only lets programs run from certain folders. If it blocks the exe, copy `MusicCapsule.exe` into `C:\Program Files\MusicCapsule` (this needs admin rights once), run it from there and tick "Start with Windows" again. You'll need admin rights again each time you replace the exe, so only do this if it's actually blocked.

## Known limits

- **Smart Shuffle** isn't part of Windows' media controls, so the capsule reads and presses Spotify's own shuffle button through Windows accessibility (the interface screen readers use). This needs Spotify's window to be open, though it can sit behind other windows. If Spotify is closed to the tray, or set to a language other than English, the shuffle button just turns plain shuffle on and off. While Spotify still has its one-off "Smart Shuffle is new" pop-up to show, its button opens a small menu instead, and the capsule picks Smart Shuffle from that menu, so you may see it flash open once.
- It can't like songs or show your queue. That would need a connection to your music account (for Spotify, the Spotify Web API), which this deliberately avoids.
- The volume slider is the app's slider in the Windows volume mixer, not the one inside the app. The two multiply together. When Spotify plays on another device through Spotify Connect, no sound comes from your PC, so there's nothing to adjust and the slider is greyed out.
- The glass refreshes about 12 times a second, dropping to 4 when nothing behind it is changing. A video playing behind the capsule looks a little choppy through the glass.
- While music plays it uses well under 1% of the CPU (about 0.3% on a typical laptop), mostly for the equaliser animation and the glass. Task Manager shows around 200 MB of memory, most of it the WPF framework that draws the window.

## Troubleshooting

Problems are logged to `%LOCALAPPDATA%\MusicCapsule\errors.log` instead of popping up.

### It doesn't start with Windows

- Right-click the capsule or tray icon and check **Start with Windows** is ticked.
- Press **Win+R** and type `shell:startup`. There should be a "Music Capsule" shortcut. Right-click it, choose **Properties** and check **Target** points at where the exe is now. If you moved the exe, start it once from its new place and the shortcut updates itself.
- Open **Settings > Apps > Startup** (or Task Manager's **Startup apps** tab) and check Music Capsule is switched on.
- If Windows asks "Do you want to run this file?" when you sign in, unblock the exe (step 3 of [option 1](#option-1-download-the-exe)).

It only starts when you sign in. Locking your PC, sleeping and waking don't count, so if it stops mid-session, start `MusicCapsule.exe` again by hand.

### It disappeared

Look in `%LOCALAPPDATA%\MusicCapsule`:

- **`events.log`** notes each start and exit and why, including crashes, sleep and wake. A last entry with no "exited" or "crashed" line after it means something outside the app ended it. "Asked to close by an app update or installer" means another program closed it while Windows kept running (see below).
- **`heartbeat.txt`** holds the last time it was seen running. It's updated every 10 minutes.

Start the capsule from File Explorer, the Start menu or the Startup shortcut, not from a terminal inside another app. Windows treats a program started from inside a Microsoft Store (MSIX) app as part of that app. Its registry settings and logs then go into that app's private storage, where Windows' own startup never sees them, and it's closed whenever that app updates.

### Taking a picture of it

Because the capsule hides from screen capture, it can save a picture of itself instead. With it running, run this in PowerShell:

```powershell
[System.Threading.EventWaitHandle]::OpenExisting("Local\MusicCapsule.Snapshot").Set()
```

That saves `%TEMP%\MusicCapsule-snapshot.png` (the capsule over whatever is behind it, so check it before sharing) and a `.txt` file next to it with position and timing figures and the playing app's ID.

### Reporting a bug

Please use the [bug report form](../../issues/new?template=bug_report.yml). The last few lines of `events.log` and `errors.log` help a lot. Have a quick look before pasting them: file paths in them can include your Windows user name.

## Uninstall

1. Right-click the capsule or the tray icon and untick **Start with Windows**. This removes the Startup shortcut.
2. Choose **Exit**.
3. Delete `MusicCapsule.exe` (or its folder, such as `%LOCALAPPDATA%\Programs\MusicCapsule`).
4. To remove its logs and saved position too, delete `%LOCALAPPDATA%\MusicCapsule` and run this in PowerShell:

   ```powershell
   Remove-Item -Recurse "HKCU:\Software\MusicCapsule"
   ```

## How it's built

It's a WPF app written entirely in C# code (no XAML), with a WinForms tray icon. It targets .NET Framework 4.8, so it can be built by the compiler that comes with Windows. The source is in `src`, and [CONTRIBUTING.md](CONTRIBUTING.md) explains what each file does.

The Linux version, in `linux`, is a separate program in Python and GTK 3 that looks and behaves the same way. It follows music apps through MPRIS, the Linux counterpart of Windows' media controls.

## Contributing

Bug reports, ideas and pull requests are welcome. [CONTRIBUTING.md](CONTRIBUTING.md) covers building, the few rules for the code (it must stay C# 5, with no packages), testing and making releases. To report a security problem, see [SECURITY.md](SECURITY.md).

## Licence

[MIT](LICENSE). Not affiliated with or endorsed by Spotify. Spotify is a trademark of Spotify AB.
