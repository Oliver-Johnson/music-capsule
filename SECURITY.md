# Security

## Reporting a problem

Please don't report security problems in a public issue. Instead, use GitHub's private reporting: open the repo's **Security** tab and choose **Report a vulnerability**, or go straight to [the private report form](../../security/advisories/new). Only the maintainer can see it, and I'll reply as soon as I can.

Only the latest release gets fixes.

## What Music Capsule does on your PC

So you can judge what matters:

- It runs as your normal user and never asks for admin rights.
- It makes no network connections and doesn't sign in to any music account.
- To draw the glass, it copies the part of the screen behind the capsule into memory several times a second. That copy is never saved or sent anywhere. The one exception is the snapshot picture, which only happens when you ask for it, and is saved in your own temp folder.
- It reads and presses Spotify's shuffle button through Windows accessibility, the interface screen readers use.
- It listens for four named events (Snapshot, Peek, Demo and DemoEnd, described in [CONTRIBUTING.md](CONTRIBUTING.md)) that any program running as you can trigger. They can only save a picture to your temp folder, open the capsule for a few seconds, or switch the demo song on and off.
- "Start with Windows" adds one shortcut to your Startup folder. Its settings live in `HKEY_CURRENT_USER\Software\MusicCapsule` and its logs in `%LOCALAPPDATA%\MusicCapsule`.

## Checking a download

Each release's `MusicCapsule.exe` is built by GitHub Actions from that release's source code; the Build workflow's log shows exactly how. A `MusicCapsule.exe.sha256` file next to it holds its checksum. To check your download matches, run this in PowerShell in the folder with the exe and compare the result with the file:

```powershell
(Get-FileHash .\MusicCapsule.exe -Algorithm SHA256).Hash.ToLower()
```

The exe isn't code-signed, which is why Windows SmartScreen warns about it the first time. If you'd rather not run a downloaded exe at all, build it yourself with `build.bat`; it takes a few seconds and needs nothing installed.
