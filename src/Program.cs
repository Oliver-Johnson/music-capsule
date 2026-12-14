// Music Capsule
// ---------------------------------------------------------------------------
// A small liquid-glass capsule that floats at the top of the screen and shows
// what's playing: Spotify, or any other app in Windows' media controls.
// Hover over it and it expands into a full player: a progress bar you can
// drag to seek, previous / play-pause / next, shuffle, repeat and a volume
// slider for the playing app alone.
//
// Build with build.bat (uses the C# compiler that ships inside Windows, so
// nothing needs installing). Written for C# 5 / .NET Framework 4.8 on purpose.
//
// How it works:
//  * Track info and controls come from Windows' own media controls (the same
//    thing that drives the media panel in Quick Settings). No Spotify login.
//  * The volume slider is Spotify's entry in the Windows volume mixer.
//  * The glass: the capsule hides itself from screen capture, copies what is
//    behind it several times a second, and bends that copy at the edges like a
//    thick lens. A side effect is that the capsule never appears in
//    screenshots or screen shares.
// ---------------------------------------------------------------------------

using System;
using System.IO;
using System.Threading;
using System.Windows;

[assembly: System.Runtime.Versioning.TargetFramework(".NETFramework,Version=v4.8", FrameworkDisplayName = ".NET Framework 4.8")]
// Shown in the exe's Properties > Details. Change Program.Version to bump it.
[assembly: System.Reflection.AssemblyTitle("Music Capsule")]
[assembly: System.Reflection.AssemblyProduct("Music Capsule")]
[assembly: System.Reflection.AssemblyDescription("A floating liquid-glass music controller for Windows")]
[assembly: System.Reflection.AssemblyCopyright("Copyright (c) 2026 Oliver Johnson. MIT License.")]
[assembly: System.Reflection.AssemblyVersion(MusicCapsule.Program.Version + ".0")]
[assembly: System.Reflection.AssemblyFileVersion(MusicCapsule.Program.Version + ".0")]
[assembly: System.Reflection.AssemblyInformationalVersion(MusicCapsule.Program.Version)]

namespace MusicCapsule
{
    // -----------------------------------------------------------------------
    // Settings you might want to tweak. Rebuild after changing.
    // -----------------------------------------------------------------------
    internal static class Settings
    {
        // Show / hide hotkey. Modifiers: 1 = Alt, 2 = Ctrl, 4 = Shift, 8 = Win.
        // Default Win+Alt+S. The key is a virtual-key code ('S' = 0x53).
        public const uint HotkeyModifiers = 8 | 1;
        public const uint HotkeyKey = 0x53;
        public const string HotkeyText = "Win+Alt+S";

        // The media app to follow. Matched against the app ID Windows reports.
        // If it isn't playing and another app is (a YouTube tab, say), the
        // capsule shows that instead while it plays. Set FollowOtherApps to
        // false to only ever show the preferred app.
        public static readonly string PreferredApp = "Spotify";
        public static readonly bool FollowOtherApps = true;

        // Expand for a few seconds when the song changes.
        public static readonly bool ExpandOnTrackChange = true;
        public static readonly int TrackChangeShowMs = 3500;

        // How long the mouse has to rest on the capsule before it expands, and
        // how long after it leaves before it shrinks back.
        public static readonly int HoverExpandDelayMs = 140;
        public static readonly int CollapseDelayMs = 650;

        // Hide when no media app is open, and while something is full screen on
        // the same display (slideshows, videos, games).
        public static readonly bool HideWhenNoMedia = true;
        public static readonly bool HideDuringFullScreen = true;

        // Glass. Distances are in pixels at 100% scaling.
        //  Refraction: how far the background bends at the very edge.
        //  RimWidth:   how far in from the edge the bending reaches.
        //  Frost:      blur radius. 0 = perfectly clear glass.
        //  ChromaticAberration: colour fringing at the rim (0 = none).
        //  Saturation: 1 = unchanged; higher makes colours behind richer.
        //  RefreshFps: how often the glass re-copies the background when idle.
        public static readonly double Refraction = 18;
        public static readonly double RimWidth = 20;
        public static readonly double Frost = 2.0;
        public static readonly double ChromaticAberration = 0.12;
        public static readonly double Saturation = 1.3;
        public static readonly int RefreshFps = 12;

        // Needed for the lens effect. If false, the capsule shows in
        // screenshots but uses plain smoked glass instead.
        public static readonly bool HideFromScreenCapture = true;

        // Gap between the top of the screen and the capsule.
        public static readonly double TopOffset = 8;

        public const string RunKeyPath = @"Software\Microsoft\Windows\CurrentVersion\Run";
        public const string RunValueName = "MusicCapsule";
        public const string StateKeyPath = @"Software\MusicCapsule";
    }

    internal static class Program
    {
        // The release version (major.minor.patch). Match the release tag, v1.0.0 and so on.
        public const string Version = "1.1.0";

        [STAThread]
        private static void Main(string[] args)
        {
            Mutex mutex;
            bool createdNew;
            try
            {
                mutex = new Mutex(true, @"Local\MusicCapsule.SingleInstance", out createdNew);
            }
            catch (UnauthorizedAccessException)
            {
                return;
            }
            if (!createdNew)
            {
                mutex.Dispose();
                return;
            }

            Note("started v" + Version + (args.Length > 0 ? " (" + string.Join(" ", args) + ")" : ""));
            // Background-thread crashes would otherwise end the app without a
            // trace in errors.log.
            AppDomain.CurrentDomain.UnhandledException += (s, e) =>
            {
                var ex = e.ExceptionObject as Exception;
                if (ex != null) Log(ex);
                Note("crashed: " + (ex == null ? "unknown error" : ex.GetType().Name + ": " + ex.Message));
            };
            System.Threading.Tasks.TaskScheduler.UnobservedTaskException += (s, e) =>
            {
                Log(e.Exception);
                e.SetObserved();
            };

            TrayApp tray = null;
            try
            {
                var app = new Application();
                app.ShutdownMode = ShutdownMode.OnExplicitShutdown;
                app.DispatcherUnhandledException += (s, e) =>
                {
                    Log(e.Exception);
                    e.Handled = true;
                };
                // Installers and app updates use the same close request as a
                // real shutdown, so check which it is.
                app.SessionEnding += (s, e) => Note(Native.SessionShuttingDown()
                    ? "Windows is ending the session (" + e.ReasonSessionEnding + ")"
                    : "asked to close by an app update or installer (Windows itself kept running)");
                tray = new TrayApp();
                app.Startup += delegate { tray.Start(); };
                app.Run();
                Note("exited normally");
            }
            catch (Exception ex)
            {
                Log(ex);
                Note("stopped by an error: " + ex.GetType().Name + ": " + ex.Message);
            }
            finally
            {
                if (tray != null) tray.Dispose();
                mutex.ReleaseMutex();
                mutex.Dispose();
            }
        }

        private static readonly object logLock = new object();

        private static string LogFolder()
        {
            string dir = Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.LocalApplicationData), "MusicCapsule");
            Directory.CreateDirectory(dir);
            return dir;
        }

        // A short diary in %LOCALAPPDATA%\MusicCapsule\events.log: when the app
        // started and stopped, and why. If it ever vanishes, the last lines
        // here (and heartbeat.txt) show when and how.
        public static void Note(string message)
        {
            try
            {
                lock (logLock)
                {
                    string file = Path.Combine(LogFolder(), "events.log");
                    var info = new FileInfo(file);
                    if (info.Exists && info.Length > 128 * 1024) info.Delete();
                    File.AppendAllText(file, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "  " + message + Environment.NewLine);
                }
            }
            catch
            {
            }
        }

        // Overwrites heartbeat.txt with the time, so the last time the app was
        // known to be running is always on record.
        public static void Heartbeat()
        {
            try
            {
                File.WriteAllText(Path.Combine(LogFolder(), "heartbeat.txt"), "Last seen running: " + DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss"));
            }
            catch
            {
            }
        }

        // Problems are written to %LOCALAPPDATA%\MusicCapsule\errors.log rather
        // than shown, so a hiccup never pops a dialog over your work.
        public static void Log(Exception ex)
        {
            try
            {
                lock (logLock)
                {
                    string file = Path.Combine(LogFolder(), "errors.log");
                    var info = new FileInfo(file);
                    if (info.Exists && info.Length > 256 * 1024) info.Delete();
                    File.AppendAllText(file, DateTime.Now.ToString("yyyy-MM-dd HH:mm:ss") + "  " + ex + Environment.NewLine + Environment.NewLine);
                }
            }
            catch
            {
            }
        }
    }
}
