# Security

## Reporting a problem

Please don't report security problems in a public issue. Instead, use GitHub's private reporting: open the repo's **Security** tab and choose **Report a vulnerability**, or go straight to [the private report form](../../security/advisories/new). Only the maintainer can see it, and I'll reply as soon as I can.

Only the latest release gets fixes.

## What Music Capsule does on your PC

So you can judge what matters.

### On Windows

- It runs as your normal user and never asks for admin rights.
- It makes no network connections and doesn't sign in to any music account.
- To draw the glass, it copies the part of the screen behind the capsule into memory several times a second. That copy is never saved or sent anywhere. The one exception is the snapshot picture, which only happens when you ask for it, and is saved in your own temp folder.
- It reads and presses Spotify's shuffle button through Windows accessibility, the interface screen readers use.
- It listens for four named events (Snapshot, Peek, Demo and DemoEnd, described in [CONTRIBUTING.md](CONTRIBUTING.md)) that any program running as you can trigger. They can only save a picture to your temp folder, open the capsule for a few seconds, or switch the demo song on and off.
- "Start with Windows" adds one shortcut to your Startup folder. Its settings live in `HKEY_CURRENT_USER\Software\MusicCapsule` and its logs in `%LOCALAPPDATA%\MusicCapsule`.

### On Linux

- It runs as your normal user and never asks for root. `install.sh` only writes inside your home folder.
- It makes no network connections, unless you turn on the `FetchCoverArt` setting. Then it downloads Spotify's cover art from the web address Spotify itself gives for each song, and nothing else. It doesn't sign in to any music account.
- It doesn't copy the screen. Ordinary screenshots can see it, and the snapshot option draws only the capsule itself.
- It reads what's playing, and sends play, pause, skip, seek, shuffle and repeat commands, through MPRIS on your session's D-Bus. It asks D-Bus which process owns each player, and reads `/proc` to match players to their sound streams.
- It changes the playing app's volume by running `pactl`.
- It owns the D-Bus name `io.github.Oliver_Johnson.MusicCapsule`. Any program running as you can use it to pass the capsule the same options as the `music-capsule` command: show, hide, expand for a few seconds, save a snapshot to a file, switch the demo song on and off, or quit.
- "Start when you sign in" adds one file, `~/.config/autostart/io.github.Oliver_Johnson.MusicCapsule.desktop`. Its logs and saved position are in `~/.local/state/music-capsule`, and settings you choose in `~/.config/music-capsule`.

## Checking a download

Each release's `MusicCapsule.exe` is built by GitHub Actions from that release's source code; the Build workflow's log shows exactly how. A `MusicCapsule.exe.sha256` file next to it holds its checksum. To check your download matches, run this in PowerShell in the folder with the exe and compare the result with the file:

```powershell
(Get-FileHash .\MusicCapsule.exe -Algorithm SHA256).Hash.ToLower()
```

The exe isn't code-signed, which is why Windows SmartScreen warns about it the first time. If you'd rather not run a downloaded exe at all, build it yourself with `build.bat`; it takes a few seconds and needs nothing installed.

The Linux download, `music-capsule-linux.tar.gz`, is packed by the same workflow, with a `music-capsule-linux.tar.gz.sha256` file next to it. In the folder with both files, run:

```sh
sha256sum -c music-capsule-linux.tar.gz.sha256
```

It's plain Python, so you can also read exactly what you're about to run, or run it straight from a clone of the repo.
