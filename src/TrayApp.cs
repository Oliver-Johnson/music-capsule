using System;
using System.Drawing;
using System.Drawing.Drawing2D;
using System.Windows.Forms;
using System.Windows.Threading;
using Microsoft.Win32;

namespace MusicCapsule
{
    // The tray icon and its menu, the hotkey, and "Start with Windows".
    internal sealed class TrayApp : IDisposable
    {
        private NotifyIcon tray;
        private ContextMenuStrip menu;
        private ToolStripMenuItem showItem, startupItem;
        private MediaController media;
        private OverlayWindow overlay;

        public void Start()
        {
            media = new MediaController(Dispatcher.CurrentDispatcher);
            overlay = new OverlayWindow(media);
            overlay.HotkeyPressed += ToggleShown;
            overlay.MenuRequested += ShowMenuAtCursor;
            overlay.Initialise();

            RefreshStartup();
            BuildTray();

            if (!overlay.RegisterHotkey())
            {
                tray.ShowBalloonTip(5000, "Music Capsule",
                    Settings.HotkeyText + " is already used by another app, so the show/hide hotkey is off. You can still use the tray icon.",
                    ToolTipIcon.Info);
            }
            media.Start();
            StartSnapshotListener();

            // Sleep and wake are noted too, in case trouble ever lines up with them.
            SystemEvents.PowerModeChanged += OnPowerModeChanged;
            Program.Heartbeat();
            var heartbeat = new DispatcherTimer(DispatcherPriority.Background);
            heartbeat.Interval = TimeSpan.FromMinutes(10);
            heartbeat.Tick += delegate { Program.Heartbeat(); };
            heartbeat.Start();
        }

        // Troubleshooting hooks, driven by named events:
        //  Local\MusicCapsule.Snapshot saves %TEMP%\MusicCapsule-snapshot.png,
        //    a picture of the capsule as you see it (screenshots can't see it).
        //  Local\MusicCapsule.Peek expands the capsule for a few seconds.
        //  Local\MusicCapsule.Demo and .DemoEnd switch a made-up demo song
        //    on and off, for screenshots (see tools\take-screenshots.ps1).
        private void StartSnapshotListener()
        {
            var dispatcher = Dispatcher.CurrentDispatcher;
            var snap = new System.Threading.EventWaitHandle(false, System.Threading.EventResetMode.AutoReset, @"Local\MusicCapsule.Snapshot");
            var peek = new System.Threading.EventWaitHandle(false, System.Threading.EventResetMode.AutoReset, @"Local\MusicCapsule.Peek");
            var demo = new System.Threading.EventWaitHandle(false, System.Threading.EventResetMode.AutoReset, @"Local\MusicCapsule.Demo");
            var demoEnd = new System.Threading.EventWaitHandle(false, System.Threading.EventResetMode.AutoReset, @"Local\MusicCapsule.DemoEnd");
            var thread = new System.Threading.Thread(() =>
            {
                string path = System.IO.Path.Combine(System.IO.Path.GetTempPath(), "MusicCapsule-snapshot.png");
                var handles = new System.Threading.WaitHandle[] { snap, peek, demo, demoEnd };
                while (true)
                {
                    int which = System.Threading.WaitHandle.WaitAny(handles);
                    dispatcher.BeginInvoke(new Action(() =>
                    {
                        try
                        {
                            if (which == 0) overlay.SaveSnapshot(path);
                            else if (which == 1) overlay.Peek(6000);
                            else if (which == 2) media.StartDemo();
                            else media.EndDemo();
                        }
                        catch (Exception ex) { Program.Log(ex); }
                    }));
                }
            });
            thread.IsBackground = true;
            thread.Start();
        }

        private void BuildTray()
        {
            menu = new ContextMenuStrip();
            showItem = new ToolStripMenuItem("Show capsule");
            showItem.ShortcutKeyDisplayString = Settings.HotkeyText;
            showItem.Checked = true;
            showItem.Click += delegate { ToggleShown(); };
            var resetItem = new ToolStripMenuItem("Move back to top centre");
            resetItem.Click += delegate { overlay.ResetPosition(); };
            startupItem = new ToolStripMenuItem("Start with Windows");
            startupItem.Checked = IsStartupEnabled();
            startupItem.Click += delegate
            {
                SetStartup(!startupItem.Checked);
                startupItem.Checked = IsStartupEnabled();
            };
            var exitItem = new ToolStripMenuItem("Exit");
            exitItem.Click += delegate { Exit(); };
            menu.Items.Add(showItem);
            menu.Items.Add(resetItem);
            menu.Items.Add(startupItem);
            menu.Items.Add(new ToolStripSeparator());
            menu.Items.Add(exitItem);

            tray = new NotifyIcon();
            tray.Icon = MakeIcon();
            tray.Text = "Music Capsule " + Program.Version;
            tray.ContextMenuStrip = menu;
            tray.MouseClick += (s, e) => { if (e.Button == MouseButtons.Left) ToggleShown(); };
            tray.Visible = true;
        }

        private void ToggleShown()
        {
            overlay.UserHidden = !overlay.UserHidden;
            showItem.Checked = !overlay.UserHidden;
        }

        private void ShowMenuAtCursor()
        {
            menu.Show(Cursor.Position);
        }

        private static void OnPowerModeChanged(object sender, PowerModeChangedEventArgs e)
        {
            if (e.Mode == PowerModes.Suspend) Program.Note("going to sleep");
            else if (e.Mode == PowerModes.Resume) Program.Note("woke up");
        }

        private void Exit()
        {
            Program.Note("Exit chosen from the menu");
            media.Stop();
            overlay.Shutdown();
            tray.Visible = false;
            System.Windows.Application.Current.Shutdown();
        }

        // A small glass capsule with a play triangle, drawn at the tray's size.
        private static Icon MakeIcon()
        {
            int size = SystemInformation.SmallIconSize.Width;
            using (var bmp = new Bitmap(size, size))
            {
                using (var g = Graphics.FromImage(bmp))
                {
                    g.SmoothingMode = SmoothingMode.AntiAlias;
                    float h = size * 0.56f, w = size * 0.94f;
                    float x = (size - w) / 2, y = (size - h) / 2;
                    using (var path = new GraphicsPath())
                    {
                        path.AddArc(x, y, h, h, 90, 180);
                        path.AddArc(x + w - h, y, h, h, 270, 180);
                        path.CloseFigure();
                        using (var fill = new LinearGradientBrush(new RectangleF(x, y, w, h), Color.FromArgb(255, 126, 87, 255), Color.FromArgb(255, 255, 93, 143), 0f))
                            g.FillPath(fill, path);
                        using (var pen = new Pen(Color.FromArgb(200, 255, 255, 255), Math.Max(1f, size / 16f)))
                            g.DrawPath(pen, path);
                    }
                    float t = h * 0.5f, cx = size / 2f + t * 0.12f, cy = size / 2f;
                    var tri = new[] { new PointF(cx - t * 0.42f, cy - t * 0.5f), new PointF(cx - t * 0.42f, cy + t * 0.5f), new PointF(cx + t * 0.5f, cy) };
                    g.FillPolygon(Brushes.White, tri);
                }
                return Icon.FromHandle(bmp.GetHicon());
            }
        }

        // "Start with Windows" is a shortcut in your Startup folder
        // (shell:startup), which is easy to see and remove by hand. Earlier
        // versions used the registry Run list; an old entry is switched over.
        private static string ShortcutPath()
        {
            return System.IO.Path.Combine(Environment.GetFolderPath(Environment.SpecialFolder.Startup), "Music Capsule.lnk");
        }

        private static bool RunEntryExists()
        {
            try
            {
                using (var key = Registry.CurrentUser.OpenSubKey(Settings.RunKeyPath))
                    return key != null && key.GetValue(Settings.RunValueName) != null;
            }
            catch (Exception)
            {
                return false;
            }
        }

        private static bool IsStartupEnabled()
        {
            return System.IO.File.Exists(ShortcutPath()) || RunEntryExists();
        }

        // If it was switched on (either way), make sure it's the Startup-folder
        // shortcut, pointing at this copy of the exe. Run at every start, so it
        // also follows the exe if the folder is ever moved.
        private static void RefreshStartup()
        {
            if (IsStartupEnabled()) SetStartup(true);
        }

        private static void SetStartup(bool enable)
        {
            try
            {
                using (var key = Registry.CurrentUser.CreateSubKey(Settings.RunKeyPath))
                {
                    if (key.GetValue(Settings.RunValueName) != null) key.DeleteValue(Settings.RunValueName);
                }
                string lnk = ShortcutPath();
                if (!enable)
                {
                    if (System.IO.File.Exists(lnk)) System.IO.File.Delete(lnk);
                    return;
                }
                string exe = System.Reflection.Assembly.GetExecutingAssembly().Location;
                // WScript.Shell makes .lnk files; reached by late binding so
                // nothing extra is needed to build.
                Type shellType = Type.GetTypeFromProgID("WScript.Shell");
                object shell = Activator.CreateInstance(shellType);
                try
                {
                    object link = shellType.InvokeMember("CreateShortcut", System.Reflection.BindingFlags.InvokeMethod, null, shell, new object[] { lnk });
                    Type linkType = link.GetType();
                    linkType.InvokeMember("TargetPath", System.Reflection.BindingFlags.SetProperty, null, link, new object[] { exe });
                    linkType.InvokeMember("Arguments", System.Reflection.BindingFlags.SetProperty, null, link, new object[] { "--startup" });
                    linkType.InvokeMember("WorkingDirectory", System.Reflection.BindingFlags.SetProperty, null, link, new object[] { System.IO.Path.GetDirectoryName(exe) });
                    linkType.InvokeMember("Description", System.Reflection.BindingFlags.SetProperty, null, link, new object[] { "Music Capsule" });
                    linkType.InvokeMember("Save", System.Reflection.BindingFlags.InvokeMethod, null, link, null);
                    System.Runtime.InteropServices.Marshal.ReleaseComObject(link);
                }
                finally
                {
                    System.Runtime.InteropServices.Marshal.ReleaseComObject(shell);
                }
            }
            catch (Exception ex)
            {
                Program.Log(ex);
            }
        }

        public void Dispose()
        {
            SystemEvents.PowerModeChanged -= OnPowerModeChanged;
            if (tray != null)
            {
                tray.Visible = false;
                tray.Dispose();
                tray = null;
            }
            if (menu != null) menu.Dispose();
        }
    }
}
