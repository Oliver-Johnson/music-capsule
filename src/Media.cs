using System;
using System.Threading.Tasks;
using System.Windows.Threading;
using Windows.Foundation;
using Windows.Media;
using Windows.Media.Control;
using Windows.Storage.Streams;

namespace MusicCapsule
{
    // What's playing right now. Read on the UI thread only.
    internal sealed class MediaSnapshot
    {
        public bool HasSession;
        public string AppId = "";
        public string Title = "", Artist = "", Album = "";
        public byte[] Art;          // encoded image (PNG / JPEG), or null
        public int ArtVersion;      // bumps whenever Art changes
        public bool IsPlaying;
        public bool CanPlayPause, CanNext, CanPrevious, CanSeek, CanShuffle, CanRepeat;
        public bool Shuffle;
        public int Repeat;          // 0 off, 1 this track, 2 whole list
        // Spotify only: off / on / Smart Shuffle as read from Spotify's own
        // button (SpotifyUi), or -1 if that isn't known.
        public int ShuffleMode = -1;
        public bool SmartAvailable;

        // 0 off, 1 shuffle, 2 Smart Shuffle.
        public int ShuffleShown
        {
            get { return ShuffleMode >= 0 ? ShuffleMode : (Shuffle ? 1 : 0); }
        }
        public TimeSpan Position, Duration;
        public DateTime PositionAtUtc;

        // Apps only report the position now and then, so work out where
        // playback has got to since.
        public TimeSpan CurrentPosition
        {
            get
            {
                TimeSpan p = Position;
                if (IsPlaying) p += DateTime.UtcNow - PositionAtUtc;
                if (p < TimeSpan.Zero) p = TimeSpan.Zero;
                if (Duration > TimeSpan.Zero && p > Duration) p = Duration;
                return p;
            }
        }

        public bool IsSpotify
        {
            get { return AppId.IndexOf("Spotify", StringComparison.OrdinalIgnoreCase) >= 0; }
        }

        // Best guess at the process that owns the session, for the volume mixer.
        public string ProcessName
        {
            get
            {
                if (IsSpotify) return "Spotify";
                string id = AppId;
                int bang = id.LastIndexOf('!');
                if (bang >= 0) id = id.Substring(bang + 1);
                if (id.EndsWith(".exe", StringComparison.OrdinalIgnoreCase)) id = id.Substring(0, id.Length - 4);
                return id;
            }
        }
    }

    // Wraps Windows' media controls (GlobalSystemMediaTransportControls).
    internal sealed class MediaController
    {
        private readonly Dispatcher ui;
        private readonly DispatcherTimer poll;
        private GlobalSystemMediaTransportControlsSessionManager manager;
        private GlobalSystemMediaTransportControlsSession session;
        private TimeSpan startTime;
        private int propsVersion;
        private uint artHash;
        private bool hadTrack;
        private int pollCount;
        private DateTime holdTimelineUntil = DateTime.MinValue;

        // After a button press the capsule shows the result straight away.
        // Apps take a moment to report the change, so for a short while any
        // report that still shows the old state is ignored.
        private bool expectPlaying, expectShuffle;
        private int expectRepeat;
        private DateTime expectPlayingUntil, expectShuffleUntil, expectRepeatUntil;
        private bool lastWindowsShuffle;
        private int shuffleReadVersion;

        private readonly TypedEventHandler<GlobalSystemMediaTransportControlsSession, MediaPropertiesChangedEventArgs> onProps;
        private readonly TypedEventHandler<GlobalSystemMediaTransportControlsSession, PlaybackInfoChangedEventArgs> onPlayback;
        private readonly TypedEventHandler<GlobalSystemMediaTransportControlsSession, TimelinePropertiesChangedEventArgs> onTimeline;

        public readonly MediaSnapshot State = new MediaSnapshot();

        // Anything changed (fires often; cheap to handle).
        public event Action Changed;
        // A different song started (not fired for the first song seen).
        public event Action TrackChanged;

        public MediaController(Dispatcher ui)
        {
            this.ui = ui;
            onProps = delegate { Post(RefreshProperties); };
            onPlayback = delegate { Post(OnPlaybackEvent); };
            onTimeline = delegate { Post(RefreshTimelineAndRaise); };
            poll = new DispatcherTimer(DispatcherPriority.Background, ui);
            poll.Interval = TimeSpan.FromMilliseconds(300);
            poll.Tick += delegate { Poll(); };
        }

        public async void Start()
        {
            try
            {
                manager = await Op(GlobalSystemMediaTransportControlsSessionManager.RequestAsync());
            }
            catch (Exception ex)
            {
                Program.Log(ex);
                return;
            }
            manager.SessionsChanged += delegate { Post(PickSession); };
            manager.CurrentSessionChanged += delegate { Post(PickSession); };
            PickSession();
            poll.Start();
        }

        public void Stop()
        {
            poll.Stop();
            Detach();
        }

        // ---- commands -------------------------------------------------------

        public void PlayPause()
        {
            if (session == null && !demo) return;
            Rebase();
            State.IsPlaying = !State.IsPlaying;
            expectPlaying = State.IsPlaying;
            expectPlayingUntil = DateTime.UtcNow.AddSeconds(2.5);
            Raise();
            Send(s => s.TryTogglePlayPauseAsync());
        }

        public void Next()
        {
            Skip(s => s.TrySkipNextAsync());
        }

        public void Previous()
        {
            Skip(s => s.TrySkipPreviousAsync());
        }

        // Either way the new (or restarted) song begins at 0:00, so show that
        // now, then look for the new song's details several times as apps
        // take a variable time to announce it.
        private void Skip(Func<GlobalSystemMediaTransportControlsSession, IAsyncOperation<bool>> command)
        {
            if (session == null && !demo) return;
            State.Position = TimeSpan.Zero;
            State.PositionAtUtc = DateTime.UtcNow;
            holdTimelineUntil = DateTime.UtcNow.AddSeconds(1.5);
            Raise();
            Send(command);
            foreach (int ms in new[] { 150, 400, 900 }) After(ms, RefreshProperties);
        }

        private void After(int ms, Action action)
        {
            var t = new DispatcherTimer(DispatcherPriority.Normal, ui);
            t.Interval = TimeSpan.FromMilliseconds(ms);
            t.Tick += delegate { t.Stop(); if (!demo) action(); };
            t.Start();
        }

        public void Seek(TimeSpan position)
        {
            if ((session == null && !demo) || !State.CanSeek) return;
            State.Position = position;
            State.PositionAtUtc = DateTime.UtcNow;
            holdTimelineUntil = DateTime.UtcNow.AddSeconds(2);
            Raise();
            long ticks = (position + startTime).Ticks;
            Send(s => s.TryChangePlaybackPositionAsync(ticks));
        }

        // Off -> shuffle -> Smart Shuffle -> off, like Spotify's own button.
        // For Spotify this presses Spotify's own shuffle button (see
        // SpotifyUi). Other apps just toggle on and off.
        public void ToggleShuffle()
        {
            if (session == null && !demo) return;
            int current = State.ShuffleShown;
            int next;
            if (current == 0) next = 1;
            else if (current == 1 && State.IsSpotify && State.SmartAvailable) next = 2;
            else next = 0;
            if (demo)
            {
                // Only the demo's own state changes; Spotify isn't touched.
                State.ShuffleMode = next;
                State.Shuffle = next != 0;
                Raise();
                return;
            }

            State.ShuffleMode = State.IsSpotify && State.ShuffleMode >= 0 ? next : -1;
            State.Shuffle = next != 0;
            expectShuffle = State.Shuffle;
            expectShuffleUntil = DateTime.UtcNow.AddSeconds(2.5);
            shuffleReadVersion++;
            Raise();

            bool value = next != 0;
            if (State.IsSpotify && State.ShuffleMode >= 0)
            {
                // Press Spotify's own button, so the capsule moves through
                // exactly the same states it does. If that can't be done,
                // fall back to Windows' plain on/off.
                int wanted = next;
                Task.Factory.StartNew(() => SpotifyUi.PressShuffle(wanted))
                    .ContinueWith(t =>
                    {
                        bool pressed = t.Exception == null && t.Result;
                        if (!pressed && wanted != 2) Send(s => s.TryChangeShuffleActiveAsync(value));
                        After(300, RefreshShuffleDetail);
                    }, TaskScheduler.FromCurrentSynchronizationContext());
            }
            else
            {
                Send(s => s.TryChangeShuffleActiveAsync(value));
                if (State.IsSpotify) After(600, RefreshShuffleDetail);
            }
        }

        // Reads Spotify's shuffle button to tell plain shuffle from Smart
        // Shuffle. Runs off the UI thread; cheap after the first time.
        public void RefreshShuffleDetail()
        {
            if (demo || !State.IsSpotify) return;
            int version = ++shuffleReadVersion;
            Task.Factory.StartNew(() =>
            {
                bool smart;
                int mode = SpotifyUi.ReadShuffle(out smart);
                Post(() =>
                {
                    if (version != shuffleReadVersion || mode < 0 || !State.IsSpotify) return;
                    State.ShuffleMode = mode;
                    // With shuffle off, Spotify's label doesn't say whether
                    // Smart Shuffle is available, so keep what was last known.
                    if (mode != 0) State.SmartAvailable = smart;
                    State.Shuffle = mode != 0;
                    expectShuffleUntil = DateTime.MinValue;
                    Raise();
                });
            });
        }

        // Off -> whole list -> this track -> off, the same order Spotify uses.
        public void CycleRepeat()
        {
            if (session == null && !demo) return;
            int next = State.Repeat == 0 ? 2 : (State.Repeat == 2 ? 1 : 0);
            State.Repeat = next;
            expectRepeat = next;
            expectRepeatUntil = DateTime.UtcNow.AddSeconds(2.5);
            Raise();
            var mode = next == 0 ? MediaPlaybackAutoRepeatMode.None : (next == 1 ? MediaPlaybackAutoRepeatMode.Track : MediaPlaybackAutoRepeatMode.List);
            Send(s => s.TryChangeAutoRepeatModeAsync(mode));
        }

        private void Send(Func<GlobalSystemMediaTransportControlsSession, IAsyncOperation<bool>> command)
        {
            var s = session;
            if (s == null || demo) return;
            try
            {
                Op(command(s)).ContinueWith(t =>
                {
                    if (t.Exception != null) Program.Log(t.Exception);
                    Post(RefreshAll);
                });
            }
            catch (Exception ex)
            {
                Program.Log(ex);
            }
        }

        // ---- choosing which app to follow -----------------------------------

        private void Poll()
        {
            if (demo)
            {
                Raise();
                return;
            }
            PickSession();
            if (session == null) return;
            RefreshPlayback();
            RefreshTimeline();
            if (++pollCount % 5 == 0) RefreshProperties();
            Raise();
        }

        private void OnPlaybackEvent()
        {
            PickSession();
            RefreshPlayback();
            Raise();
        }

        private static bool IsPlaying(GlobalSystemMediaTransportControlsSession s)
        {
            try
            {
                return s.GetPlaybackInfo().PlaybackStatus == GlobalSystemMediaTransportControlsSessionPlaybackStatus.Playing;
            }
            catch (Exception)
            {
                return false;
            }
        }

        // Priority: preferred app playing, then any other app playing, then the
        // preferred app paused, then whatever Windows calls the current session.
        private void PickSession()
        {
            if (manager == null) return;
            GlobalSystemMediaTransportControlsSession preferred = null, otherPlaying = null, best = null;
            try
            {
                string pref = Settings.PreferredApp ?? "";
                foreach (var s in manager.GetSessions())
                {
                    bool isPref = pref.Length > 0 && s.SourceAppUserModelId.IndexOf(pref, StringComparison.OrdinalIgnoreCase) >= 0;
                    bool playing = IsPlaying(s);
                    if (isPref)
                    {
                        if (preferred == null || playing) preferred = s;
                    }
                    else if (playing && otherPlaying == null)
                    {
                        otherPlaying = s;
                    }
                }
                if (preferred != null && IsPlaying(preferred)) best = preferred;
                else if (Settings.FollowOtherApps && otherPlaying != null) best = otherPlaying;
                else if (preferred != null) best = preferred;
                else if (Settings.FollowOtherApps) best = manager.GetCurrentSession();
            }
            catch (Exception ex)
            {
                Program.Log(ex);
            }

            if (ReferenceEquals(best, session)) return;
            Detach();
            session = best;
            Attach();
            if (session == null)
            {
                State.HasSession = false;
                State.IsPlaying = false;
                Raise();
                return;
            }
            RefreshAll();
        }

        private void Attach()
        {
            if (session == null) return;
            try
            {
                session.MediaPropertiesChanged += onProps;
                session.PlaybackInfoChanged += onPlayback;
                session.TimelinePropertiesChanged += onTimeline;
            }
            catch (Exception ex)
            {
                Program.Log(ex);
            }
        }

        private void Detach()
        {
            if (session == null) return;
            try
            {
                session.MediaPropertiesChanged -= onProps;
                session.PlaybackInfoChanged -= onPlayback;
                session.TimelinePropertiesChanged -= onTimeline;
            }
            catch (Exception)
            {
            }
        }

        // ---- reading state --------------------------------------------------

        private void RefreshAll()
        {
            RefreshPlayback();
            RefreshTimeline();
            Raise();
            RefreshProperties();
        }

        private void RefreshTimelineAndRaise()
        {
            RefreshTimeline();
            Raise();
        }

        private void RefreshPlayback()
        {
            var s = session;
            if (s == null) return;
            try
            {
                var info = s.GetPlaybackInfo();
                DateTime now = DateTime.UtcNow;
                bool playing = info.PlaybackStatus == GlobalSystemMediaTransportControlsSessionPlaybackStatus.Playing;
                if (now < expectPlayingUntil && playing != expectPlaying) playing = State.IsPlaying;
                else expectPlayingUntil = DateTime.MinValue;
                if (playing != State.IsPlaying) Rebase();
                State.HasSession = true;
                string appId = s.SourceAppUserModelId ?? "";
                if (appId != State.AppId)
                {
                    State.ShuffleMode = -1;
                    State.SmartAvailable = false;
                }
                State.AppId = appId;
                State.IsPlaying = playing;
                var c = info.Controls;
                State.CanPlayPause = c.IsPlayPauseToggleEnabled || c.IsPlayEnabled || c.IsPauseEnabled;
                State.CanNext = c.IsNextEnabled;
                State.CanPrevious = c.IsPreviousEnabled;
                State.CanSeek = c.IsPlaybackPositionEnabled;
                State.CanShuffle = c.IsShuffleEnabled;
                State.CanRepeat = c.IsRepeatEnabled;
                bool? shuffleValue = info.IsShuffleActive;
                bool shuffle = shuffleValue.HasValue && shuffleValue.Value;
                if (shuffle != lastWindowsShuffle)
                {
                    // Changed outside the capsule (in Spotify, say): re-read
                    // Spotify's button to see which kind of shuffle it is.
                    lastWindowsShuffle = shuffle;
                    if (State.IsSpotify) After(200, RefreshShuffleDetail);
                }
                // Once Spotify's own button can be read, it's the better source:
                // Windows' value can lag behind by a second or so and doesn't
                // know about Smart Shuffle. Then a change in Windows' value only
                // prompts a fresh look at the button (above).
                if (now >= expectShuffleUntil && State.ShuffleMode < 0) State.Shuffle = shuffle;

                MediaPlaybackAutoRepeatMode? repeatValue = info.AutoRepeatMode;
                int repeat;
                if (!repeatValue.HasValue || repeatValue.Value == MediaPlaybackAutoRepeatMode.None) repeat = 0;
                else repeat = repeatValue.Value == MediaPlaybackAutoRepeatMode.Track ? 1 : 2;
                if (now < expectRepeatUntil && repeat != expectRepeat) repeat = State.Repeat;
                else expectRepeatUntil = DateTime.MinValue;
                State.Repeat = repeat;
            }
            catch (Exception ex)
            {
                Program.Log(ex);
            }
        }

        private void RefreshTimeline()
        {
            var s = session;
            if (s == null) return;
            try
            {
                var t = s.GetTimelineProperties();
                DateTime at = t.LastUpdatedTime.UtcDateTime;
                DateTime now = DateTime.UtcNow;
                if (at.Year < 2000 || at > now.AddMinutes(1)) at = now;
                // Right after a seek, ignore older reports so the bar doesn't jump back.
                if (now < holdTimelineUntil && at < holdTimelineUntil.AddSeconds(-2)) return;
                startTime = t.StartTime;
                TimeSpan duration = t.EndTime - t.StartTime;
                State.Duration = duration < TimeSpan.Zero ? TimeSpan.Zero : duration;
                State.Position = t.Position - t.StartTime;
                State.PositionAtUtc = at;
            }
            catch (Exception ex)
            {
                Program.Log(ex);
            }
        }

        private async void RefreshProperties()
        {
            var s = session;
            if (s == null || demo) return;
            int version = ++propsVersion;
            try
            {
                var p = await Op(s.TryGetMediaPropertiesAsync());
                if (p == null || demo || version != propsVersion || !ReferenceEquals(s, session)) return;

                string title = p.Title ?? "", artist = p.Artist ?? "", album = p.AlbumTitle ?? "";
                if (artist.Length == 0 && p.AlbumArtist != null) artist = p.AlbumArtist;
                byte[] art = await ReadThumbnail(p.Thumbnail);
                if (demo || version != propsVersion || !ReferenceEquals(s, session)) return;

                bool newTrack = title != State.Title || artist != State.Artist || album != State.Album;
                State.Title = title;
                State.Artist = artist;
                State.Album = album;

                uint hash = Hash(art);
                if (hash != artHash)
                {
                    artHash = hash;
                    State.Art = art;
                    State.ArtVersion++;
                }
                Raise();

                if (newTrack && title.Length > 0)
                {
                    if (hadTrack && TrackChanged != null) TrackChanged();
                    hadTrack = true;
                    // Spotify often sends the new title first and the new
                    // cover a moment later, so look again shortly.
                    var again = new DispatcherTimer(DispatcherPriority.Background, ui);
                    again.Interval = TimeSpan.FromMilliseconds(900);
                    again.Tick += delegate { again.Stop(); RefreshProperties(); };
                    again.Start();
                }
            }
            catch (Exception ex)
            {
                Program.Log(ex);
            }
        }

        private static async Task<byte[]> ReadThumbnail(IRandomAccessStreamReference thumbnail)
        {
            if (thumbnail == null) return null;
            try
            {
                using (var stream = await Op(thumbnail.OpenReadAsync()))
                {
                    ulong size = stream.Size;
                    if (size == 0 || size > 16 * 1024 * 1024) return null;
                    using (var reader = new DataReader(stream))
                    {
                        uint n = await Op(reader.LoadAsync((uint)size));
                        var bytes = new byte[n];
                        reader.ReadBytes(bytes);
                        return bytes;
                    }
                }
            }
            catch (Exception ex)
            {
                Program.Log(ex);
                return null;
            }
        }

        private static uint Hash(byte[] data)
        {
            if (data == null) return 0;
            uint h = 2166136261;
            for (int i = 0; i < data.Length; i += 7) h = (h ^ data[i]) * 16777619;
            return h ^ (uint)data.Length;
        }

        // Freeze the extrapolated position so pausing doesn't make it jump.
        private void Rebase()
        {
            State.Position = State.CurrentPosition;
            State.PositionAtUtc = DateTime.UtcNow;
        }

        private void Raise()
        {
            if (Changed != null) Changed();
        }

        private void Post(Action action)
        {
            ui.BeginInvoke(new Action(() => { if (!demo) action(); }));
        }

        // ---- demo mode --------------------------------------------------------
        // A made-up song with drawn cover art, for screenshots that shouldn't
        // show anyone's real music. Turned on by the Local\MusicCapsule.Demo
        // event and off by Local\MusicCapsule.DemoEnd (see
        // tools\take-screenshots.ps1). It switches itself off after a minute in
        // case nothing turns it off. While it's on, the buttons only change the
        // demo, never the real app.

        private bool demo;
        private DispatcherTimer demoTimer;

        public bool InDemo { get { return demo; } }

        public void StartDemo()
        {
            if (demoTimer == null)
            {
                demoTimer = new DispatcherTimer(DispatcherPriority.Normal, ui);
                demoTimer.Interval = TimeSpan.FromMinutes(1);
                demoTimer.Tick += delegate { EndDemo(); };
            }
            demoTimer.Stop();
            demoTimer.Start();
            if (demo) return;
            demo = true;
            State.HasSession = true;
            State.AppId = "Spotify (demo)";
            State.Title = "Glass Horizon";
            State.Artist = "Nova Lights";
            State.Album = "Afterglow";
            State.Art = DemoArt();
            State.ArtVersion++;
            State.IsPlaying = true;
            State.CanPlayPause = State.CanNext = State.CanPrevious = true;
            State.CanSeek = State.CanShuffle = State.CanRepeat = true;
            State.ShuffleMode = 2;
            State.SmartAvailable = true;
            State.Shuffle = true;
            State.Repeat = 0;
            State.Duration = TimeSpan.FromSeconds(214);
            State.Position = TimeSpan.FromSeconds(82);
            State.PositionAtUtc = DateTime.UtcNow;
            Raise();
        }

        public void EndDemo()
        {
            if (demoTimer != null) demoTimer.Stop();
            if (!demo) return;
            demo = false;
            // Forget the demo completely and read the real app afresh, without
            // treating the real song as a track change.
            Detach();
            session = null;
            State.HasSession = false;
            State.AppId = "";
            State.Title = State.Artist = State.Album = "";
            State.ShuffleMode = -1;
            State.SmartAvailable = false;
            artHash = 0;
            hadTrack = false;
            expectPlayingUntil = expectShuffleUntil = expectRepeatUntil = DateTime.MinValue;
            if (manager != null) PickSession();
            Raise();
        }

        // Cover art for the demo: a sunset over a striped horizon.
        private static byte[] DemoArt()
        {
            const int size = 300;
            using (var bmp = new System.Drawing.Bitmap(size, size))
            {
                using (var g = System.Drawing.Graphics.FromImage(bmp))
                {
                    g.SmoothingMode = System.Drawing.Drawing2D.SmoothingMode.AntiAlias;
                    var all = new System.Drawing.Rectangle(0, 0, size, size);
                    using (var sky = new System.Drawing.Drawing2D.LinearGradientBrush(all, System.Drawing.Color.FromArgb(40, 20, 90), System.Drawing.Color.FromArgb(255, 110, 90), 90f))
                    {
                        var blend = new System.Drawing.Drawing2D.ColorBlend(3);
                        blend.Colors = new[] { System.Drawing.Color.FromArgb(34, 18, 82), System.Drawing.Color.FromArgb(214, 50, 140), System.Drawing.Color.FromArgb(255, 150, 80) };
                        blend.Positions = new[] { 0f, 0.6f, 1f };
                        sky.InterpolationColors = blend;
                        g.FillRectangle(sky, all);
                    }
                    var sun = new System.Drawing.RectangleF(size * 0.22f, size * 0.30f, size * 0.56f, size * 0.56f);
                    using (var glow = new System.Drawing.Drawing2D.LinearGradientBrush(sun, System.Drawing.Color.FromArgb(255, 240, 150), System.Drawing.Color.FromArgb(255, 90, 120), 90f))
                        g.FillEllipse(glow, sun);
                    // Gaps across the lower half of the sun, wider towards the bottom.
                    using (var gap = new System.Drawing.SolidBrush(System.Drawing.Color.FromArgb(150, 40, 20, 90)))
                    {
                        float y = size * 0.60f;
                        for (int i = 1; i <= 6; i++)
                        {
                            g.FillRectangle(gap, 0, y, size, i * 1.6f);
                            y += size * 0.045f + i * 1.6f;
                        }
                    }
                    using (var ground = new System.Drawing.SolidBrush(System.Drawing.Color.FromArgb(230, 24, 12, 60)))
                        g.FillRectangle(ground, 0, size * 0.80f, size, size * 0.20f);
                    using (var line = new System.Drawing.Pen(System.Drawing.Color.FromArgb(160, 255, 120, 200), 2f))
                    {
                        for (int i = -6; i <= 6; i++)
                            g.DrawLine(line, size / 2f + i * 8f, size * 0.80f, size / 2f + i * 60f, size);
                        for (int i = 0; i < 4; i++)
                        {
                            float y = size * 0.80f + (float)Math.Pow(i + 1, 1.6) * 6f;
                            g.DrawLine(line, 0, y, size, y);
                        }
                    }
                }
                using (var ms = new System.IO.MemoryStream())
                {
                    bmp.Save(ms, System.Drawing.Imaging.ImageFormat.Png);
                    return ms.ToArray();
                }
            }
        }

        // Turns a WinRT async operation into a Task without needing the
        // Windows SDK's helper assemblies.
        internal static Task<T> Op<T>(IAsyncOperation<T> op)
        {
            var tcs = new TaskCompletionSource<T>();
            op.Completed = (o, status) =>
            {
                try
                {
                    if (status == AsyncStatus.Completed) tcs.TrySetResult(o.GetResults());
                    else if (status == AsyncStatus.Error) tcs.TrySetException(((IAsyncInfo)o).ErrorCode ?? new Exception("Media operation failed"));
                    else tcs.TrySetCanceled();
                }
                catch (Exception ex)
                {
                    tcs.TrySetException(ex);
                }
            };
            return tcs.Task;
        }
    }
}
