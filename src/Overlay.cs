using System;
using System.Diagnostics;
using System.Windows;
using System.Windows.Input;
using System.Windows.Interop;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Threading;
using Microsoft.Win32;

namespace MusicCapsule
{
    internal sealed partial class OverlayWindow : Window
    {
        // Sizes in pixels at 100% scaling.
        private const double CapW = 300, CapH = 46, CapR = 23;
        private const double ExpW = 384, ExpH = 218, ExpR = 30;
        // Room around the glass for the shadow and the springy overshoot.
        private const double PadSide = 34, PadTop = 14, PadBottom = 44;
        // The window's fixed size in pixels at 100% scaling.
        private const double WinWDip = ExpW + 2 * PadSide, WinHDip = PadTop + ExpH + 22 + PadBottom;

        private readonly MediaController media;
        private readonly LensRenderer lens = new LensRenderer();
        private IntPtr hwnd;
        private bool lensAvailable;

        // Two springs (width and height) so the capsule morphs rather than
        // simply scaling: it widens a little ahead of dropping down.
        private double pW, vW, pH, vH, target;
        private bool animating;
        private DateTime lastFrame, framesUntil;

        // Where the capsule lives, in physical pixels: the centre of its top
        // edge, or of its bottom edge when it's in the lower half of a display.
        private int capX, capY;
        private bool anchorBottom;

        private readonly DispatcherTimer lensTimer, tickTimer, hoverTimer, collapseTimer;
        private int tickCount;
        private bool wantVisible, userHidden, fullscreenHidden;
        private bool moving;
        private int artVersion = -1;
        private bool? shownPlaying;
        private DateTime trackPeekUntil, volumePeekUntil, lastVolumeSet;
        private bool volumeAvailable, muted;
        private double volumeLevel;

        public event Action HotkeyPressed;
        public event Action MenuRequested;

        public OverlayWindow(MediaController media)
        {
            this.media = media;
            Title = "Music Capsule";
            WindowStyle = WindowStyle.None;
            AllowsTransparency = true;
            Background = Brushes.Transparent;
            ResizeMode = ResizeMode.NoResize;
            ShowInTaskbar = false;
            ShowActivated = false;
            Topmost = true;
            UseLayoutRounding = true;
            WindowStartupLocation = WindowStartupLocation.Manual;
            Width = WinWDip;
            Height = WinHDip;
            Left = -20000;
            Top = -20000;
            Opacity = 0;

            BuildVisuals();
            ApplySpring();
            WireControls();

            // Picks up new copies of the background from the capture thread.
            lensTimer = new DispatcherTimer(DispatcherPriority.Render);
            lensTimer.Interval = TimeSpan.FromMilliseconds(33);
            lensTimer.Tick += delegate { if (!animating) RenderLens(false); };

            tickTimer = new DispatcherTimer(DispatcherPriority.Background);
            tickTimer.Interval = TimeSpan.FromMilliseconds(250);
            tickTimer.Tick += delegate { OnTick(); };

            hoverTimer = new DispatcherTimer();
            hoverTimer.Interval = TimeSpan.FromMilliseconds(Settings.HoverExpandDelayMs);
            hoverTimer.Tick += delegate { hoverTimer.Stop(); Expand(); };

            collapseTimer = new DispatcherTimer();
            collapseTimer.Tick += delegate { collapseTimer.Stop(); TryCollapse(); };

            SourceInitialized += OnSourceInitialized;
            media.Changed += ApplyState;
            media.TrackChanged += OnTrackChanged;
            LocationChanged += delegate { UpdateCaptureRegion(); KickFrames(150); };
            DpiChanged += delegate
            {
                Dispatcher.BeginInvoke(new Action(() =>
                {
                    if (!dragging && !posAnimating) PlaceCapsule();
                    KickFrames(300);
                }));
            };
        }

        // ---- setup -------------------------------------------------------

        // Creates the window handle without showing anything yet.
        public void Initialise()
        {
            new WindowInteropHelper(this).EnsureHandle();
            ApplyState();
            tickTimer.Start();
        }

        private void OnSourceInitialized(object sender, EventArgs e)
        {
            hwnd = new WindowInteropHelper(this).Handle;
            Native.AddExStyle(hwnd, Native.WS_EX_TOOLWINDOW | Native.WS_EX_NOACTIVATE);
            lensAvailable = Settings.HideFromScreenCapture && Native.SetWindowDisplayAffinity(hwnd, Native.WDA_EXCLUDEFROMCAPTURE);
            if (lensAvailable) lensRect.Fill = lensBrush;
            HwndSource.FromHwnd(hwnd).AddHook(WndProc);
            LoadPosition();
            PlaceCapsule();
        }

        private IntPtr WndProc(IntPtr h, int msg, IntPtr wParam, IntPtr lParam, ref bool handled)
        {
            if (msg == Native.WM_HOTKEY)
            {
                handled = true;
                if (HotkeyPressed != null) HotkeyPressed();
            }
            else if (msg == 0x007E /* WM_DISPLAYCHANGE */)
            {
                OnDisplaysChanged();
            }
            else if (msg == Native.WM_MOUSEACTIVATE)
            {
                // Clicking the capsule never takes focus from the app you're in.
                handled = true;
                return new IntPtr(Native.MA_NOACTIVATE);
            }
            return IntPtr.Zero;
        }

        private bool hotkeyOk;

        public bool RegisterHotkey()
        {
            hotkeyOk = hwnd != IntPtr.Zero && Native.RegisterHotKey(hwnd, 1, Settings.HotkeyModifiers | Native.MOD_NOREPEAT, Settings.HotkeyKey);
            return hotkeyOk;
        }

        public void Shutdown()
        {
            if (hwnd != IntPtr.Zero) Native.UnregisterHotKey(hwnd, 1);
            lensTimer.Stop();
            tickTimer.Stop();
            if (animating) CompositionTarget.Rendering -= OnFrame;
            lens.Dispose();
            Close();
        }

        private void WireControls()
        {
            miniPlay.Click += media.PlayPause;
            playButton.Click += media.PlayPause;
            nextButton.Click += media.Next;
            prevButton.Click += media.Previous;
            shuffleButton.Click += media.ToggleShuffle;
            repeatButton.Click += media.CycleRepeat;
            openButton.Click += OpenApp;
            volButton.Click += ToggleMute;

            progress.Dragging += v => { timeNow.Text = Format(TimeSpan.FromSeconds(v * media.State.Duration.TotalSeconds)); };
            progress.Committed += v => media.Seek(TimeSpan.FromSeconds(v * media.State.Duration.TotalSeconds));
            volume.Dragging += v => SetVolume(v, false);
            volume.Committed += v => SetVolume(v, true);

            MouseButtonEventHandler openArt = (s, e) => { e.Handled = true; OpenApp(); };
            miniArt.MouseLeftButtonUp += openArt;
            fullArt.MouseLeftButtonUp += openArt;
            miniArt.MouseLeftButtonDown += (s, e) => e.Handled = true;
            fullArt.MouseLeftButtonDown += (s, e) => e.Handled = true;

            glass.MouseEnter += delegate
            {
                collapseTimer.Stop();
                UpdateHoverIntent();
            };
            glass.MouseLeave += delegate
            {
                hoverTimer.Stop();
                ScheduleCollapse(Settings.CollapseDelayMs);
                UpdateCaptureRegion();
            };
            glass.MouseMove += OnBodyMove;
            glass.MouseLeftButtonDown += OnBodyDown;
            glass.MouseLeftButtonUp += OnBodyUp;
            glass.LostMouseCapture += delegate
            {
                dragArmed = false;
                if (dragging) EndDrag();
            };
            glass.MouseRightButtonUp += (s, e) =>
            {
                e.Handled = true;
                if (MenuRequested != null) MenuRequested();
            };
            glass.MouseWheel += OnWheel;
        }

        // ---- showing and hiding ------------------------------------------

        public bool UserHidden
        {
            get { return userHidden; }
            set { userHidden = value; UpdateVisibility(); }
        }

        private void UpdateVisibility()
        {
            bool want = !userHidden && !fullscreenHidden && !(Settings.HideWhenNoMedia && !media.State.HasSession);
            if (want == wantVisible) return;
            wantVisible = want;
            if (want)
            {
                if (!IsVisible)
                {
                    Opacity = 0;
                    Show();
                    PlaceCapsule();
                }
                UpdateCaptureRegion();
                lens.Kick();
                RenderLens(true);
                lensTimer.Start();
                Fade(1, null);
            }
            else
            {
                hoverTimer.Stop();
                Fade(0, delegate
                {
                    if (wantVisible) return;
                    lensTimer.Stop();
                    lens.SetRegion(0, 0, 0, 0);
                    Hide();
                    pW = pH = target = 0;
                    vW = vH = 0;
                    ApplySpring();
                });
            }
        }

        private void Fade(double to, Action done)
        {
            var a = new DoubleAnimation(to, TimeSpan.FromMilliseconds(220));
            if (done != null) a.Completed += delegate { done(); };
            BeginAnimation(OpacityProperty, a);
        }

        // ---- expanding and collapsing --------------------------------------

        private void Expand()
        {
            if (!wantVisible) return;
            SetTarget(1);
        }

        private void ScheduleCollapse(int ms)
        {
            collapseTimer.Stop();
            collapseTimer.Interval = TimeSpan.FromMilliseconds(Math.Max(50, ms));
            collapseTimer.Start();
        }

        private void TryCollapse()
        {
            if (progress.IsDragging || volume.IsDragging || moving) return;
            if (CursorOverGlass()) return;
            DateTime now = DateTime.UtcNow;
            if (now < trackPeekUntil)
            {
                ScheduleCollapse((int)(trackPeekUntil - now).TotalMilliseconds + 20);
                return;
            }
            SetTarget(0);
        }

        private void OnTrackChanged()
        {
            if (Settings.ExpandOnTrackChange) Peek(Settings.TrackChangeShowMs);
        }

        // Expand for a while, then shrink back unless the mouse is on it.
        public void Peek(int ms)
        {
            if (!wantVisible) return;
            trackPeekUntil = DateTime.UtcNow.AddMilliseconds(ms);
            Expand();
            ScheduleCollapse(ms);
        }

        private void SetTarget(double t)
        {
            if (target == t) return;
            target = t;
            if (t > 0.5)
            {
                RefreshVolume();
                media.RefreshShuffleDetail();
            }
            UpdateCaptureRegion();
            StartFrames();
        }

        private void KickFrames(int ms)
        {
            DateTime until = DateTime.UtcNow.AddMilliseconds(ms);
            if (until > framesUntil) framesUntil = until;
            StartFrames();
        }

        private void StartFrames()
        {
            if (animating) return;
            animating = true;
            lastFrame = DateTime.UtcNow;
            CompositionTarget.Rendering += OnFrame;
        }

        private void OnFrame(object sender, EventArgs e)
        {
            DateTime now = DateTime.UtcNow;
            double dt = (now - lastFrame).TotalSeconds;
            lastFrame = now;
            if (dt > 0.05) dt = 0.05;
            if (dt < 0) dt = 0;

            const int steps = 4;
            double h = dt / steps;
            for (int i = 0; i < steps; i++)
            {
                double aW = 340 * (target - pW) - 27 * vW;
                vW += aW * h;
                pW += vW * h;
                double aH = 250 * (target - pH) - 25 * vH;
                vH += aH * h;
                pH += vH * h;
            }
            bool settled = Math.Abs(target - pW) < 0.0015 && Math.Abs(vW) < 0.003 && Math.Abs(target - pH) < 0.0015 && Math.Abs(vH) < 0.003;
            if (settled)
            {
                pW = pH = target;
                vW = vH = 0;
            }
            StepMotion(dt);
            ApplySpring();
            RenderLens(false);

            if (settled && MotionSettled() && now > framesUntil)
            {
                CompositionTarget.Rendering -= OnFrame;
                animating = false;
                // Back to copying just the area around the small capsule.
                UpdateCaptureRegion();
            }
        }

        private void ApplySpring()
        {
            double w = Lerp(CapW, ExpW, pW), h = Lerp(CapH, ExpH, pH);
            double r = Math.Min(Lerp(CapR, ExpR, Clamp01(pH)), h / 2);
            host.Width = w;
            host.Height = h;
            clip.Rect = new Rect(0, 0, w, h);
            clip.RadiusX = clip.RadiusY = r;
            var cr = new CornerRadius(r);
            shadow.CornerRadius = cr;
            washLayer.CornerRadius = tintLayer.CornerRadius = sheen.CornerRadius = rim.CornerRadius = cr;
            rimInner.CornerRadius = new CornerRadius(Math.Max(0, r - 1));

            mini.Opacity = Clamp01(1 - pH * 3.2);
            mini.IsHitTestVisible = pH < 0.4;
            full.Opacity = Clamp01((pH - 0.4) / 0.5);
            full.IsHitTestVisible = pH > 0.6;
            double s = 0.9 + 0.1 * Clamp01(pH);
            fullScale.ScaleX = fullScale.ScaleY = s;
        }

        // ---- the glass -----------------------------------------------------

        private double DeviceScale()
        {
            var source = PresentationSource.FromVisual(this);
            if (source == null || source.CompositionTarget == null) return 1;
            return source.CompositionTarget.TransformToDevice.M11;
        }

        // The glass's rectangle on screen in physical pixels, worked out from
        // the window position rather than WPF layout, which lags a frame.
        private Native.RECT GlassScreenRect()
        {
            Native.RECT win;
            Native.GetWindowRect(hwnd, out win);
            double s = DeviceScale();
            double w = host.Width, h = host.Height;
            double left = (WinWDip - w) / 2;
            double top = anchorBottom ? WinHDip - PadBottom - h : PadTop;
            var r = new Native.RECT();
            r.Left = win.Left + (int)Math.Round(left * s);
            r.Top = win.Top + (int)Math.Round(top * s);
            r.Right = r.Left + (int)Math.Round(w * s);
            r.Bottom = r.Top + (int)Math.Round(h * s);
            return r;
        }

        private readonly Stopwatch renderClock = new Stopwatch();
        private int renderCount;

        // Troubleshooting: saves what's on screen where the window is (the
        // background, which screen capture can see, with the capsule drawn on
        // top) plus how long each glass frame takes to draw.
        public void SaveSnapshot(string pngPath)
        {
            if (hwnd == IntPtr.Zero) return;
            Native.RECT r;
            Native.GetWindowRect(hwnd, out r);
            double s = DeviceScale();
            using (var bg = new System.Drawing.Bitmap(r.Width, r.Height))
            {
                using (var g = System.Drawing.Graphics.FromImage(bg))
                {
                    g.CopyFromScreen(r.Left, r.Top, 0, 0, new System.Drawing.Size(r.Width, r.Height));
                    if (IsVisible)
                    {
                        var rtb = new System.Windows.Media.Imaging.RenderTargetBitmap(r.Width, r.Height, 96 * s, 96 * s, PixelFormats.Pbgra32);
                        rtb.Render(root);
                        var enc = new System.Windows.Media.Imaging.PngBitmapEncoder();
                        enc.Frames.Add(System.Windows.Media.Imaging.BitmapFrame.Create(rtb));
                        using (var ms = new System.IO.MemoryStream())
                        {
                            enc.Save(ms);
                            ms.Position = 0;
                            using (var top = new System.Drawing.Bitmap(ms)) g.DrawImage(top, 0, 0, r.Width, r.Height);
                        }
                    }
                }
                bg.Save(pngPath, System.Drawing.Imaging.ImageFormat.Png);
            }
            double avg = renderCount > 0 ? renderClock.Elapsed.TotalMilliseconds / renderCount : 0;
            System.IO.File.WriteAllText(System.IO.Path.ChangeExtension(pngPath, ".txt"),
                DebugGeometry() + "\r\n" +
                "lens=" + lensAvailable + " hotkey=" + hotkeyOk + " visible=" + IsVisible + " scale=" + s + " frames=" + renderCount +
                " avgMs=" + avg.ToString("0.00") +
                " captures=" + lens.Captures + " captureAvgMs=" + (lens.Captures > 0 ? lens.CaptureClock.Elapsed.TotalMilliseconds / lens.Captures : 0).ToString("0.00") +
                " draws=" + lens.Draws + " drawAvgMs=" + (lens.Draws > 0 ? lens.DrawClock.Elapsed.TotalMilliseconds / lens.Draws : 0).ToString("0.00") + " lum=" + lens.Luminance.ToString("0.00") + " target=" + target +
                " title=" + media.State.Title + " app=" + media.State.AppId + " playing=" + media.State.IsPlaying +
                " shuffle=" + media.State.Shuffle + " shuffleMode=" + media.State.ShuffleMode + " smartAvailable=" + media.State.SmartAvailable +
                " volume=" + (volumeAvailable ? volumeLevel.ToString("0.00") + (muted ? " (muted)" : "") : "unavailable") + " process=" + media.State.ProcessName);
        }

        private string DebugGeometry()
        {
            Native.RECT w;
            Native.GetWindowRect(hwnd, out w);
            var g = GlassScreenRect();
            Native.POINT c;
            Native.GetCursorPos(out c);
            return "window=" + w.Left + "," + w.Top + " " + w.Width + "x" + w.Height +
                " glass=" + g.Left + "," + g.Top + " " + g.Width + "x" + g.Height +
                " cursor=" + c.X + "," + c.Y + " overGlass=" + CursorOverGlass() + " wpfMouseOver=" + glass.IsMouseOver +
                " hoverTimer=" + hoverTimer.IsEnabled + " playZone=" + InPlayZone() + " moves=" + mouseMoves;
        }

        private int mouseMoves;

        private void RenderLens(bool force)
        {
            if (!lensAvailable || hwnd == IntPtr.Zero || !IsVisible) return;
            try
            {
                double s = DeviceScale();
                var r = GlassScreenRect();
                renderClock.Start();
                bool drawn = lens.Render(r.Left, r.Top, r.Width, r.Height, clip.RadiusX * s, s, force);
                renderClock.Stop();
                if (drawn) renderCount++;
                if (drawn)
                {
                    if (!ReferenceEquals(lensBrush.ImageSource, lens.Bitmap)) lensBrush.ImageSource = lens.Bitmap;
                    lensBrush.Viewbox = new Rect(0, 0, r.Width, r.Height);
                    // Dark text over bright backgrounds, white over dark, with
                    // a gap between the two so it doesn't flicker.
                    double lum = lens.Luminance;
                    if (!Theme.DarkText && lum > 0.64) Theme.SetDarkText(true);
                    else if (Theme.DarkText && lum < 0.52) Theme.SetDarkText(false);
                }
            }
            catch (Exception ex)
            {
                Program.Log(ex);
            }
        }

        // Tells the capture thread which part of the screen to keep copying.
        // Sitting small and untouched (most of the time), it only needs the
        // area around the capsule, and not as often. As soon as the mouse is
        // on it, or it's expanding or moving, it copies the whole window area
        // so the glass can grow without waiting for a new copy.
        private void UpdateCaptureRegion()
        {
            if (!lensAvailable || hwnd == IntPtr.Zero) return;
            if (!wantVisible)
            {
                lens.SetRegion(0, 0, 0, 0);
                return;
            }
            double s = DeviceScale();
            int m = LensRenderer.Margin(s);
            bool active = dragging || posAnimating || target > 0.5 || pH > 0.01 || hoverTimer.IsEnabled || glass.IsMouseOver;
            lens.Active = active;
            if (!active)
            {
                var g = GlassScreenRect();
                lens.SetRegion(g.Left - m, g.Top - m, g.Width + 2 * m, g.Height + 2 * m);
                return;
            }
            Native.RECT r;
            Native.GetWindowRect(hwnd, out r);
            // While moving, copy a wider area so the glass always has
            // background to draw from, even before the next copy arrives.
            if (dragging || posAnimating) m += (int)(160 * s);
            lens.SetRegion(r.Left - m, r.Top - m, r.Width + 2 * m, r.Height + 2 * m);
        }

        private bool CursorOverGlass()
        {
            if (hwnd == IntPtr.Zero || !IsVisible) return false;
            Native.POINT p;
            if (!Native.GetCursorPos(out p)) return false;
            var r = GlassScreenRect();
            return p.X >= r.Left && p.X < r.Right && p.Y >= r.Top && p.Y < r.Bottom;
        }

        // ---- media state -----------------------------------------------------

        private void ApplyState()
        {
            var st = media.State;
            string title = st.Title.Length > 0 ? st.Title : (st.HasSession ? "Nothing playing" : "Spotify isn't open");
            if (title != miniTitle.Text && miniTitle.Text.Length > 0)
            {
                // New song: fade the words in rather than snapping.
                var fade = new DoubleAnimation(0.15, 1, TimeSpan.FromMilliseconds(320));
                foreach (UIElement t in new UIElement[] { miniTitle, miniArtist, fullTitle, fullArtist, fullAlbum }) t.BeginAnimation(OpacityProperty, fade);
            }
            miniTitle.Text = fullTitle.Text = title;
            if (DateTime.UtcNow > volumePeekUntil) miniArtist.Text = st.Artist;
            fullArtist.Text = st.Artist;
            fullAlbum.Text = st.Album;

            if (!shownPlaying.HasValue || shownPlaying.Value != st.IsPlaying)
            {
                bool animate = shownPlaying.HasValue;
                shownPlaying = st.IsPlaying;
                miniPlay.SetContent(st.IsPlaying ? Theme.PauseIcon(11) : Theme.PlayIcon(11), animate);
                playButton.SetContent(st.IsPlaying ? Theme.PauseIcon(16) : Theme.PlayIcon(16), animate);
            }
            eq.SetPlaying(st.IsPlaying);

            miniPlay.Dimmed = playButton.Dimmed = st.HasSession && !st.CanPlayPause;
            prevButton.Dimmed = !st.CanPrevious;
            nextButton.Dimmed = !st.CanNext;
            int shuffle = st.ShuffleShown;
            shuffleButton.IsOn = shuffle != 0;
            shuffleButton.Dimmed = !st.CanShuffle;
            SetSparkle(shuffle == 2);
            shuffleButton.ToolTip = shuffle == 2 ? "Smart Shuffle" : (shuffle == 1 ? (st.SmartAvailable ? "Shuffle (click for Smart Shuffle)" : "Shuffle") : "Shuffle off");
            repeatButton.IsOn = st.Repeat != 0;
            repeatGlyph.Text = st.Repeat == 1 ? Theme.GlyphRepeatOne : Theme.GlyphRepeatAll;
            repeatButton.Dimmed = !st.CanRepeat;
            progress.IsHitTestVisible = st.CanSeek;
            openButton.Visibility = st.IsSpotify || !st.HasSession ? Visibility.Visible : Visibility.Collapsed;

            if (st.ArtVersion != artVersion)
            {
                artVersion = st.ArtVersion;
                SetArt(ArtTools.Decode(st.Art));
            }
            UpdateProgress();
            UpdateVisibility();
        }

        private bool sparkleShown;

        // The little star on the shuffle button that marks Smart Shuffle.
        private void SetSparkle(bool on)
        {
            if (on == sparkleShown) return;
            sparkleShown = on;
            var dur = TimeSpan.FromMilliseconds(on ? 380 : 180);
            var grow = new DoubleAnimation(on ? 0.2 : 1, on ? 1 : 0.2, dur);
            if (on) grow.EasingFunction = new BackEase { Amplitude = 0.6, EasingMode = EasingMode.EaseOut };
            sparkleScale.BeginAnimation(ScaleTransform.ScaleXProperty, grow);
            sparkleScale.BeginAnimation(ScaleTransform.ScaleYProperty, grow);
            sparkle.BeginAnimation(OpacityProperty, new DoubleAnimation(on ? 1 : 0, dur));
        }

        private void SetArt(System.Windows.Media.Imaging.BitmapSource art)
        {
            Color c;
            if (art == null)
            {
                miniArt.Background = Placeholder();
                fullArt.Background = Placeholder();
                miniArt.Child = Theme.Glyph(Theme.GlyphMusic, 14);
                fullArt.Child = Theme.Glyph(Theme.GlyphMusic, 24);
                ((System.Windows.Controls.TextBlock)miniArt.Child).Foreground = Brushes.White;
                ((System.Windows.Controls.TextBlock)fullArt.Child).Foreground = Brushes.White;
                c = Color.FromRgb(140, 100, 230);
            }
            else
            {
                var brush = new ImageBrush(art);
                brush.Stretch = Stretch.UniformToFill;
                brush.Freeze();
                miniArt.Background = brush;
                fullArt.Background = brush;
                miniArt.Child = null;
                fullArt.Child = null;
                c = ArtTools.Dominant(art);
            }
            var fadeIn = new DoubleAnimation(0.25, 1, TimeSpan.FromMilliseconds(300));
            miniArt.BeginAnimation(OpacityProperty, fadeIn);
            fullArt.BeginAnimation(OpacityProperty, fadeIn);
            byte alpha = lensAvailable ? (byte)78 : (byte)110;
            var dur = TimeSpan.FromMilliseconds(600);
            tintStop0.BeginAnimation(GradientStop.ColorProperty, new ColorAnimation(Color.FromArgb(alpha, c.R, c.G, c.B), dur));
            tintStop1.BeginAnimation(GradientStop.ColorProperty, new ColorAnimation(Color.FromArgb(0, c.R, c.G, c.B), dur));
        }

        private void UpdateProgress()
        {
            var st = media.State;
            TimeSpan pos = st.CurrentPosition, dur = st.Duration;
            if (!progress.IsDragging)
            {
                progress.Value = dur.TotalSeconds > 0 ? pos.TotalSeconds / dur.TotalSeconds : 0;
                timeNow.Text = dur > TimeSpan.Zero ? Format(pos) : "";
            }
            timeTotal.Text = dur > TimeSpan.Zero ? Format(dur) : "";
        }

        private static string Format(TimeSpan t)
        {
            if (t < TimeSpan.Zero) t = TimeSpan.Zero;
            return t.TotalHours >= 1 ? t.ToString(@"h\:mm\:ss") : ((int)t.TotalMinutes) + ":" + t.Seconds.ToString("00");
        }

        private void OnTick()
        {
            tickCount++;
            if (IsVisible) UpdateProgress();

            if (DateTime.UtcNow > volumePeekUntil && volumePeekUntil != DateTime.MinValue)
            {
                volumePeekUntil = DateTime.MinValue;
                miniArtist.Text = media.State.Artist;
            }

            // If the mouse left without WPF noticing, still collapse.
            if (target > 0.5 && !collapseTimer.IsEnabled && !moving && !CursorOverGlass()) ScheduleCollapse(Settings.CollapseDelayMs);

            if (tickCount % 4 == 0) EnsureWindowSize();
            if (tickCount % 4 == 0 && Settings.HideDuringFullScreen && hwnd != IntPtr.Zero)
            {
                bool fs = Native.IsFullScreenOn(Native.MonitorAt(capX, capY), hwnd);
                if (fs != fullscreenHidden)
                {
                    fullscreenHidden = fs;
                    UpdateVisibility();
                }
            }
            if (tickCount % 8 == 0 && IsVisible)
            {
                // Some apps push themselves above other topmost windows.
                Native.SetWindowPos(hwnd, Native.HWND_TOPMOST, 0, 0, 0, 0, Native.SWP_NOMOVE | Native.SWP_NOSIZE | Native.SWP_NOACTIVATE);
                if (target > 0.5 && !volume.IsDragging) RefreshVolume();
                // Catches shuffle changes made in Spotify itself (Windows'
                // media controls don't report Smart Shuffle).
                if (target > 0.5) media.RefreshShuffleDetail();
            }
        }

        // ---- volume ------------------------------------------------------------

        private double demoVolume = 0.7;

        private void RefreshVolume()
        {
            float v;
            // The demo song has its own pretend volume, so the real app's
            // volume is neither shown nor changed.
            if (media.InDemo)
            {
                muted = false;
                v = (float)demoVolume;
            }
            else v = AppVolume.Get(media.State.ProcessName, out muted);
            volumeAvailable = v >= 0;
            volRow.Opacity = volumeAvailable ? 1 : 0.35;
            volRow.IsHitTestVisible = volumeAvailable;
            if (!volumeAvailable) return;
            volumeLevel = v;
            volume.Value = muted ? 0 : v;
            ShowVolume(muted ? 0 : v);
        }

        private void ShowVolume(double v)
        {
            volGlyph.Text = Theme.VolumeGlyph(v, muted);
            volPct.Text = ((int)Math.Round(v * 100)) + "%";
        }

        private void SetVolume(double v, bool final)
        {
            if (!volumeAvailable) return;
            volumeLevel = v;
            muted = false;
            ShowVolume(v);
            DateTime now = DateTime.UtcNow;
            if (media.InDemo)
            {
                demoVolume = v;
                return;
            }
            if (final || (now - lastVolumeSet).TotalMilliseconds > 40)
            {
                lastVolumeSet = now;
                AppVolume.Set(media.State.ProcessName, (float)v);
            }
        }

        private void ToggleMute()
        {
            if (!volumeAvailable || media.InDemo) return;
            AppVolume.SetMute(media.State.ProcessName, !muted);
            RefreshVolume();
        }

        private void OnWheel(object sender, MouseWheelEventArgs e)
        {
            e.Handled = true;
            if (target < 0.5) RefreshVolume();
            if (!volumeAvailable) return;
            double v = Clamp01((muted ? 0 : volumeLevel) + 0.05 * e.Delta / 120.0);
            SetVolume(v, true);
            volume.Value = v;
            if (target < 0.5)
            {
                miniArtist.Text = "Volume " + ((int)Math.Round(v * 100)) + "%";
                volumePeekUntil = DateTime.UtcNow.AddMilliseconds(1400);
            }
        }

        private void OpenApp()
        {
            var st = media.State;
            if (st.HasSession && !st.IsSpotify) return;
            try
            {
                Process.Start("spotify:");
            }
            catch (Exception ex)
            {
                Program.Log(ex);
            }
        }

        // ---- moving --------------------------------------------------------

        // Dragging is done by hand rather than with Windows' own window drag:
        // every frame the window is moved to follow the cursor and the glass is
        // redrawn for the new spot in the same frame, so what's seen through
        // it stays put instead of trailing behind. While held, the capsule
        // lifts slightly and stretches in the direction it's moving.

        private bool dragArmed, dragging, posAnimating;
        private Native.POINT dragStartCursor;
        private int dragStartLeft, dragStartTop, winX = int.MinValue, winY, lastWinX, lastWinY;
        private double velX, velY, liftP, liftV, liftTarget, stretchX = 1, stretchY = 1;
        private double posX, posY, posVX, posVY;
        private int posTargetX, posTargetY;

        private void OnBodyDown(object sender, MouseButtonEventArgs e)
        {
            e.Handled = true;
            Native.GetCursorPos(out dragStartCursor);
            Native.RECT r;
            Native.GetWindowRect(hwnd, out r);
            dragStartLeft = r.Left;
            dragStartTop = r.Top;
            dragArmed = true;
            glass.CaptureMouse();
        }

        // While the capsule is small, the play/pause end of it is a plain
        // button: resting there doesn't expand anything, so the button stays
        // put to be clicked. Anywhere else on the capsule expands it as usual.
        // The zone starts a little left of the button so the mouse can arrive
        // from the side without setting off the expand on the way past.
        private bool InPlayZone()
        {
            if (target > 0.5 || miniPlay.ActualWidth <= 0) return false;
            return Mouse.GetPosition(miniPlay).X >= -12;
        }

        private void UpdateHoverIntent()
        {
            if (dragArmed || dragging || target >= 1) return;
            if (InPlayZone()) hoverTimer.Stop();
            else if (!hoverTimer.IsEnabled)
            {
                hoverTimer.Start();
                // Start copying the full area now, so the background is ready
                // by the time the capsule begins to grow.
                UpdateCaptureRegion();
            }
        }

        private void OnBodyMove(object sender, MouseEventArgs e)
        {
            mouseMoves++;
            UpdateHoverIntent();
            if (!dragArmed || dragging) return;
            Native.POINT c;
            Native.GetCursorPos(out c);
            if (Math.Abs(c.X - dragStartCursor.X) + Math.Abs(c.Y - dragStartCursor.Y) > 4) BeginDrag();
        }

        private void OnBodyUp(object sender, MouseButtonEventArgs e)
        {
            if (!dragArmed) return;
            e.Handled = true;
            bool wasDragging = dragging;
            dragArmed = false;
            if (dragging) EndDrag();
            glass.ReleaseMouseCapture();
            if (!wasDragging) Expand();
        }

        private void BeginDrag()
        {
            dragging = true;
            moving = true;
            posAnimating = false;
            hoverTimer.Stop();
            collapseTimer.Stop();
            lastWinX = winX = dragStartLeft;
            lastWinY = winY = dragStartTop;
            velX = velY = 0;
            liftTarget = 1;
            lens.Fast = true;
            UpdateCaptureRegion();
            StartFrames();
        }

        private void EndDrag()
        {
            dragging = false;
            liftTarget = 0;
            lens.Fast = false;
            OnDragEnded();
            moving = posAnimating;
            KickFrames(500);
        }

        // Called every frame while dragging or gliding.
        private void StepMotion(double dt)
        {
            if (dragging)
            {
                Native.POINT c;
                Native.GetCursorPos(out c);
                int nx = dragStartLeft + (c.X - dragStartCursor.X), ny = dragStartTop + (c.Y - dragStartCursor.Y);
                MoveWindowTo(nx, ny);
                if (dt > 0)
                {
                    velX = velX * 0.6 + 0.4 * (nx - lastWinX) / dt;
                    velY = velY * 0.6 + 0.4 * (ny - lastWinY) / dt;
                }
                lastWinX = nx;
                lastWinY = ny;
            }
            else if (posAnimating)
            {
                const int steps = 4;
                double h = dt / steps;
                for (int i = 0; i < steps; i++)
                {
                    posVX += (260 * (posTargetX - posX) - 26 * posVX) * h;
                    posVY += (260 * (posTargetY - posY) - 26 * posVY) * h;
                    posX += posVX * h;
                    posY += posVY * h;
                }
                velX = posVX;
                velY = posVY;
                if (Math.Abs(posTargetX - posX) < 0.5 && Math.Abs(posTargetY - posY) < 0.5 && Math.Abs(posVX) < 20 && Math.Abs(posVY) < 20)
                {
                    posAnimating = false;
                    moving = false;
                    MoveWindowTo(posTargetX, posTargetY);
                    UpdateCaptureRegion();
                }
                else
                {
                    MoveWindowTo((int)Math.Round(posX), (int)Math.Round(posY));
                }
            }
            else
            {
                double decay = Math.Exp(-dt * 12);
                velX *= decay;
                velY *= decay;
            }

            // Lift: a soft spring towards 1 while held, back to 0 when let go.
            for (int i = 0; i < 4; i++)
            {
                double h = dt / 4;
                liftV += (320 * (liftTarget - liftP) - 20 * liftV) * h;
                liftP += liftV * h;
            }
            // Stretch along the direction of travel, squeeze across it.
            double s = DeviceScale();
            double ax = Math.Min(Math.Abs(velX) / s / 4500, 0.045), ay = Math.Min(Math.Abs(velY) / s / 4500, 0.045);
            double tx = 1 + ax - ay * 0.5, ty = 1 + ay - ax * 0.5;
            double k = Math.Min(1, dt * 14);
            stretchX += (tx - stretchX) * k;
            stretchY += (ty - stretchY) * k;

            double lift = 1 + 0.035 * liftP;
            hostScale.ScaleX = lift * stretchX;
            hostScale.ScaleY = lift * stretchY;
            shadowEffect.BlurRadius = 32 + 16 * liftP;
            shadowEffect.ShadowDepth = 10 + 9 * liftP;
            shadowEffect.Opacity = 0.38 + 0.12 * liftP;
        }

        private bool MotionSettled()
        {
            return !dragging && !posAnimating && Math.Abs(liftP - liftTarget) < 0.002 && Math.Abs(liftV) < 0.01
                && Math.Abs(stretchX - 1) < 0.001 && Math.Abs(stretchY - 1) < 0.001;
        }

        private void MoveWindowTo(int x, int y)
        {
            if (x == winX && y == winY) return;
            winX = x;
            winY = y;
            Native.SetWindowPos(hwnd, IntPtr.Zero, x, y, 0, 0, Native.SWP_NOSIZE | Native.SWP_NOZORDER | Native.SWP_NOACTIVATE);
            UpdateCaptureRegion();
        }

        private void OnDragEnded()
        {
            var g = GlassScreenRect();
            int cx = (g.Left + g.Right) / 2, cy = (g.Top + g.Bottom) / 2;
            IntPtr mon = Native.MonitorAt(cx, cy);
            var m = Native.MonitorInfo(mon).rcMonitor;
            double s = Native.MonitorScale(mon);
            int snapX = m.Left + m.Width / 2, snapY = m.Top + (int)Math.Round(Settings.TopOffset * s);
            bool snap = Math.Abs(cx - snapX) < 48 * s && Math.Abs(g.Top - snapY) < 48 * s;

            // First re-anchor without visibly moving anything (top edge in the
            // upper half of a display, bottom edge in the lower half)...
            anchorBottom = !snap && cy > m.Top + m.Height / 2;
            capX = cx;
            capY = anchorBottom ? g.Bottom : g.Top;
            PlaceCapsule(false);
            // ...then glide into place if it was dropped near the top centre.
            if (snap)
            {
                capX = snapX;
                capY = snapY;
                PlaceCapsule(true);
            }
            SavePosition();
        }

        // Back to the top centre of whichever display the capsule is on now.
        public void ResetPosition()
        {
            IntPtr mon = Native.MonitorAt(capX, capY);
            if (hwnd != IntPtr.Zero)
            {
                var g = GlassScreenRect();
                mon = Native.MonitorAt((g.Left + g.Right) / 2, (g.Top + g.Bottom) / 2);
            }
            SetTopCentre(mon);
            SavePosition();
            PlaceCapsule(IsVisible);
            KickFrames(300);
        }

        private void PlaceCapsule()
        {
            PlaceCapsule(false);
        }

        private void PlaceCapsule(bool glide)
        {
            if (hwnd == IntPtr.Zero) return;
            IntPtr mon = Native.MonitorAt(capX, capY);
            double s = Native.MonitorScale(mon);
            var align = anchorBottom ? VerticalAlignment.Bottom : VerticalAlignment.Top;
            host.VerticalAlignment = align;
            host.Margin = anchorBottom ? new Thickness(0, 0, 0, PadBottom) : new Thickness(0, PadTop, 0, 0);
            mini.VerticalAlignment = align;
            full.VerticalAlignment = align;
            fullScale.CenterY = 0;
            full.RenderTransformOrigin = new Point(0.5, anchorBottom ? 1 : 0);

            // The window's size in real pixels is set here every time, from the
            // scaling of the display it's going to: Windows doesn't always
            // resize it when the scaling changes (for example when a laptop is
            // undocked), and then the expanded player gets its sides cut off.
            int winW = (int)Math.Round(WinWDip * s), winH = (int)Math.Round(WinHDip * s);
            int left = capX - winW / 2;
            int top = anchorBottom ? capY - (int)Math.Round((WinHDip - PadBottom) * s) : capY - (int)Math.Round(PadTop * s);
            Native.RECT r;
            Native.GetWindowRect(hwnd, out r);
            if (glide)
            {
                if (r.Width != winW || r.Height != winH)
                    Native.SetWindowPos(hwnd, IntPtr.Zero, r.Left, r.Top, winW, winH, Native.SWP_NOZORDER | Native.SWP_NOACTIVATE);
                posX = r.Left;
                posY = r.Top;
                posVX = posVY = 0;
                posTargetX = left;
                posTargetY = top;
                posAnimating = true;
                moving = true;
                UpdateCaptureRegion();
                StartFrames();
            }
            else
            {
                posAnimating = false;
                winX = left;
                winY = top;
                Native.SetWindowPos(hwnd, IntPtr.Zero, left, top, winW, winH, Native.SWP_NOZORDER | Native.SWP_NOACTIVATE);
                UpdateCaptureRegion();
            }
        }

        private DateTime lastSizeFix;

        // Safety net, checked once a second: if the window's pixel size no
        // longer matches its display's scaling, put it right.
        private void EnsureWindowSize()
        {
            if (hwnd == IntPtr.Zero || !IsVisible || dragging || posAnimating) return;
            if ((DateTime.UtcNow - lastSizeFix).TotalSeconds < 3) return;
            double s = DeviceScale();
            Native.RECT r;
            Native.GetWindowRect(hwnd, out r);
            if (Math.Abs(r.Width - WinWDip * s) <= 2 && Math.Abs(r.Height - WinHDip * s) <= 2) return;
            lastSizeFix = DateTime.UtcNow;
            PlaceCapsule();
            KickFrames(300);
        }

        // Displays were added, removed or rearranged (docking, undocking).
        // Re-check the saved spot: if its display is gone, use the top centre
        // of the main display for now; the saved spot is kept, so the capsule
        // goes back there when that display returns.
        private void OnDisplaysChanged()
        {
            if (displayTimer == null)
            {
                displayTimer = new DispatcherTimer();
                displayTimer.Interval = TimeSpan.FromMilliseconds(700);
                displayTimer.Tick += delegate
                {
                    displayTimer.Stop();
                    if (dragging) return;
                    LoadPosition();
                    PlaceCapsule();
                    KickFrames(300);
                };
            }
            displayTimer.Stop();
            displayTimer.Start();
        }

        private DispatcherTimer displayTimer;

        // The main display's top centre (the main display always contains 0,0).
        private void SetDefaultPosition()
        {
            SetTopCentre(Native.MonitorAt(0, 0));
        }

        private void SetTopCentre(IntPtr mon)
        {
            var m = Native.MonitorInfo(mon).rcMonitor;
            capX = m.Left + m.Width / 2;
            capY = m.Top + (int)Math.Round(Settings.TopOffset * Native.MonitorScale(mon));
            anchorBottom = false;
        }

        private void LoadPosition()
        {
            SetDefaultPosition();
            try
            {
                using (var key = Registry.CurrentUser.OpenSubKey(Settings.StateKeyPath))
                {
                    if (key == null) return;
                    object x = key.GetValue("CapsuleX"), y = key.GetValue("CapsuleY"), b = key.GetValue("AnchorBottom");
                    if (!(x is int) || !(y is int)) return;
                    int px = (int)x, py = (int)y;
                    // Only use it if that spot is still on a connected display.
                    var m = Native.MonitorInfo(Native.MonitorAt(px, py)).rcMonitor;
                    if (px < m.Left || px >= m.Right || py < m.Top || py > m.Bottom) return;
                    capX = px;
                    capY = py;
                    anchorBottom = b is int && (int)b != 0;
                }
            }
            catch (Exception ex)
            {
                Program.Log(ex);
            }
        }

        private void SavePosition()
        {
            try
            {
                using (var key = Registry.CurrentUser.CreateSubKey(Settings.StateKeyPath))
                {
                    key.SetValue("CapsuleX", capX, RegistryValueKind.DWord);
                    key.SetValue("CapsuleY", capY, RegistryValueKind.DWord);
                    key.SetValue("AnchorBottom", anchorBottom ? 1 : 0, RegistryValueKind.DWord);
                }
            }
            catch (Exception ex)
            {
                Program.Log(ex);
            }
        }

        private static double Lerp(double a, double b, double t)
        {
            return a + (b - a) * t;
        }

        private static double Clamp01(double v)
        {
            return v < 0 ? 0 : (v > 1 ? 1 : v);
        }
    }
}
