using System;
using System.Threading;
using System.Windows;
using System.Windows.Media;
using System.Windows.Media.Imaging;

namespace MusicCapsule
{
    // Makes the "lens" glass. A background thread keeps a copy of the screen
    // behind the capsule's window (the window itself is excluded from
    // capture). Each frame, the part behind the glass is blurred a little and
    // bent near the edges so the rim shows what's just outside it, squeezed
    // in, the way a thick piece of glass does. Red, green and blue bend by
    // slightly different amounts, which gives a faint colour fringe.
    //
    // Copying the screen takes ~10-15 ms (Windows has to read it back from
    // the graphics card), which is why it happens off the UI thread and only
    // a few times a second. Drawing the glass from the copy is ~1-2 ms.
    internal sealed unsafe class LensRenderer : IDisposable
    {
        private sealed class Capture
        {
            public IntPtr Dc, Dib, Old;
            public int* Bits;
            public int AllocW, AllocH;
            public int X, Y, W, H;
        }

        private readonly object sync = new object();
        private readonly AutoResetEvent wake = new AutoResetEvent(false);
        private Thread worker;
        private volatile bool stopping;
        private volatile bool fast;
        private int reqX, reqY, reqW, reqH;
        private Capture front = new Capture(), back = new Capture();
        private int frontVersion;
        private uint frontHash;

        private int[] bufA = new int[0], bufB = new int[0];
        private int[] mapR, mapG, mapB;
        private int mapW, mapH, mapCw;
        private double mapRadius, mapScale;
        private WriteableBitmap bitmap;
        private int lastVersion = -1, lastX = int.MinValue, lastY, lastW, lastH;
        private double lastRadius;
        private uint lastOutHash;

        // Average brightness of what's behind the glass, 0-1.
        public double Luminance = 0.3;

        // Timing, for the troubleshooting snapshot.
        public readonly System.Diagnostics.Stopwatch CaptureClock = new System.Diagnostics.Stopwatch();
        public readonly System.Diagnostics.Stopwatch DrawClock = new System.Diagnostics.Stopwatch();
        public int Captures, Draws;

        public WriteableBitmap Bitmap { get { return bitmap; } }

        public static int Margin(double scale)
        {
            return (int)Math.Ceiling((Settings.Refraction * (1 + Settings.ChromaticAberration) + Settings.Frost * 2 + 3) * scale);
        }

        // ---- capture thread -------------------------------------------------

        // The screen area to keep a copy of, in physical pixels. Width 0 pauses.
        public void SetRegion(int x, int y, int w, int h)
        {
            bool start;
            lock (sync)
            {
                bool changed = x != reqX || y != reqY || w != reqW || h != reqH;
                reqX = x; reqY = y; reqW = w; reqH = h;
                start = worker == null && w > 0;
                if (changed && w > 0) wake.Set();
            }
            if (start)
            {
                worker = new Thread(WorkerLoop);
                worker.IsBackground = true;
                worker.Name = "Lens capture";
                worker.Start();
            }
        }

        // Fast mode copies the screen continuously (while the capsule is being
        // dragged). Active (mouse on it, expanded) is RefreshFps; otherwise
        // half that. Either drops further when nothing behind the capsule has
        // changed for a while: 4 a second when active, 2 when not.
        public bool Fast
        {
            set { fast = value; if (value) wake.Set(); }
        }

        public bool Active
        {
            set
            {
                if (value && !active) wake.Set();
                active = value;
            }
        }

        private volatile bool active = true;

        public void Kick()
        {
            wake.Set();
        }

        private void WorkerLoop()
        {
            int sameStreak = 0;
            int normal = 1000 / Math.Max(1, Settings.RefreshFps);
            while (!stopping)
            {
                int wait;
                if (fast) wait = 8;
                else if (active) wait = sameStreak > 12 ? 250 : normal;
                else wait = sameStreak > 12 ? 500 : normal * 2;
                wake.WaitOne(wait);
                if (stopping) break;

                int x, y, w, h;
                lock (sync)
                {
                    x = reqX; y = reqY; w = reqW; h = reqH;
                }
                if (w <= 0 || h <= 0) continue;
                try
                {
                    if (!EnsureCapture(back, w, h)) continue;
                    IntPtr screen = Native.GetDC(IntPtr.Zero);
                    if (screen == IntPtr.Zero) continue;
                    CaptureClock.Start();
                    Native.BitBlt(back.Dc, 0, 0, w, h, screen, x, y, Native.SRCCOPY);
                    Native.GdiFlush();
                    CaptureClock.Stop();
                    Native.ReleaseDC(IntPtr.Zero, screen);
                    Captures++;
                    back.X = x; back.Y = y; back.W = w; back.H = h;

                    uint hash = 2166136261;
                    for (int yy = 0; yy < h; yy += 2)
                    {
                        int* row = back.Bits + yy * back.AllocW;
                        for (int xx = 0; xx < w; xx += 3) hash = (hash ^ (uint)row[xx]) * 16777619;
                    }

                    lock (sync)
                    {
                        bool moved = back.X != front.X || back.Y != front.Y || back.W != front.W || back.H != front.H;
                        var t = front; front = back; back = t;
                        if (moved || hash != frontHash)
                        {
                            frontHash = hash;
                            frontVersion++;
                            sameStreak = 0;
                        }
                        else
                        {
                            sameStreak++;
                        }
                    }
                }
                catch (Exception ex)
                {
                    Program.Log(ex);
                }
            }
        }

        private static bool EnsureCapture(Capture c, int w, int h)
        {
            if (c.Dib != IntPtr.Zero && w <= c.AllocW && h <= c.AllocH) return true;
            Free(c);
            int nw = w + 64, nh = h + 64;
            IntPtr screen = Native.GetDC(IntPtr.Zero);
            c.Dc = Native.CreateCompatibleDC(screen);
            Native.ReleaseDC(IntPtr.Zero, screen);
            var bmi = new Native.BITMAPINFOHEADER();
            bmi.biSize = 40;
            bmi.biWidth = nw;
            bmi.biHeight = -nh; // top-down
            bmi.biPlanes = 1;
            bmi.biBitCount = 32;
            IntPtr bits;
            c.Dib = Native.CreateDIBSection(c.Dc, ref bmi, 0, out bits, IntPtr.Zero, 0);
            if (c.Dib == IntPtr.Zero || bits == IntPtr.Zero)
            {
                Free(c);
                return false;
            }
            c.Old = Native.SelectObject(c.Dc, c.Dib);
            c.Bits = (int*)bits;
            c.AllocW = nw;
            c.AllocH = nh;
            return true;
        }

        private static void Free(Capture c)
        {
            if (c.Dc != IntPtr.Zero)
            {
                if (c.Old != IntPtr.Zero) Native.SelectObject(c.Dc, c.Old);
                Native.DeleteDC(c.Dc);
            }
            if (c.Dib != IntPtr.Zero) Native.DeleteObject(c.Dib);
            c.Dc = c.Dib = c.Old = IntPtr.Zero;
            c.Bits = null;
            c.AllocW = c.AllocH = 0;
        }

        // ---- drawing (UI thread) ----------------------------------------------

        // x, y, w, h: the glass on screen, in physical pixels. Returns true if
        // the bitmap was redrawn.
        public bool Render(int x, int y, int w, int h, double radius, double scale, bool force)
        {
            if (w < 4 || h < 4) return false;
            int margin = Margin(scale);
            int cw = w + 2 * margin, ch = h + 2 * margin;
            int n = cw * ch;
            if (bufA.Length < n)
            {
                bufA = new int[n];
                bufB = new int[n];
            }
            var mon = Native.MonitorInfo(Native.MonitorAt(x + w / 2, y + h / 2)).rcMonitor;

            fixed (int* a = bufA, b = bufB)
            {
                lock (sync)
                {
                    if (frontVersion == 0) return false;
                    bool sameGeometry = x == lastX && y == lastY && w == lastW && h == lastH && Math.Abs(radius - lastRadius) < 0.01;
                    if (!force && sameGeometry && frontVersion == lastVersion && bitmap != null) return false;
                    lastVersion = frontVersion;
                    lastX = x; lastY = y; lastW = w; lastH = h; lastRadius = radius;

                    // Usable source area: inside both the copy and the display.
                    // Anything outside repeats the nearest usable pixel, so the
                    // rim never picks up black from off the edge of the screen.
                    int ox = x - margin, oy = y - margin;
                    int vx0 = Math.Max(front.X, mon.Left) - ox, vy0 = Math.Max(front.Y, mon.Top) - oy;
                    int vx1 = Math.Min(front.X + front.W, mon.Right) - ox, vy1 = Math.Min(front.Y + front.H, mon.Bottom) - oy;
                    if (vx0 < 0) vx0 = 0;
                    if (vy0 < 0) vy0 = 0;
                    if (vx1 > cw) vx1 = cw;
                    if (vy1 > ch) vy1 = ch;
                    if (vx1 <= vx0 || vy1 <= vy0) return false;

                    DrawClock.Start();
                    int sxOff = ox - front.X, syOff = oy - front.Y;
                    for (int yy = 0; yy < ch; yy++)
                    {
                        int sy = yy < vy0 ? vy0 : (yy >= vy1 ? vy1 - 1 : yy);
                        int* src = front.Bits + (sy + syOff) * front.AllocW + sxOff;
                        int* dst = a + yy * cw;
                        for (int xx = 0; xx < cw; xx++)
                        {
                            int sx = xx < vx0 ? vx0 : (xx >= vx1 ? vx1 - 1 : xx);
                            dst[xx] = src[sx];
                        }
                    }
                    DrawClock.Stop();
                }

                DrawClock.Start();
                try
                {
                    // Skip the rest if what's behind the glass hasn't changed
                    // (the copy may have changed somewhere else in the window).
                    uint hash = 2166136261;
                    for (int i = 0; i < n; i += 5) hash = (hash ^ (uint)a[i]) * 16777619;
                    hash ^= (uint)(w * 73856093) ^ (uint)(h * 19349663) ^ (uint)(radius * 1000);
                    if (!force && hash == lastOutHash && bitmap != null) return false;
                    lastOutHash = hash;

                    int r = (int)Math.Round(Settings.Frost * scale);
                    if (r > 0)
                    {
                        BoxBlurH(a, b, cw, ch, r);
                        BoxBlurV(b, a, cw, ch, r);
                        BoxBlurH(a, b, cw, ch, r);
                        BoxBlurV(b, a, cw, ch, r);
                    }
                    EnsureMap(w, h, cw, margin, radius, scale);
                    EnsureBitmap(w, h);
                    Compose(a, w, h);
                    Draws++;
                }
                finally
                {
                    DrawClock.Stop();
                }
            }
            return true;
        }

        private void Compose(int* a, int w, int h)
        {
            bitmap.Lock();
            try
            {
                int* outp = (int*)bitmap.BackBuffer;
                int stride = bitmap.BackBufferStride / 4;
                int satK = (int)(Settings.Saturation * 256);
                long lumSum = 0;
                int lumCount = 0;
                const int Opaque = unchecked((int)0xFF000000);

                fixed (int* mr = mapR, mg = mapG, mb = mapB)
                {
                    int k = 0;
                    for (int yy = 0; yy < h; yy++)
                    {
                        int* orow = outp + yy * stride;
                        for (int xx = 0; xx < w; xx++, k++)
                        {
                            int R = (a[mr[k]] >> 16) & 255;
                            int G = (a[mg[k]] >> 8) & 255;
                            int B = a[mb[k]] & 255;
                            int L = (R * 54 + G * 183 + B * 19) >> 8;
                            R = L + (((R - L) * satK) >> 8);
                            G = L + (((G - L) * satK) >> 8);
                            B = L + (((B - L) * satK) >> 8);
                            if (R < 0) R = 0; else if (R > 255) R = 255;
                            if (G < 0) G = 0; else if (G > 255) G = 255;
                            if (B < 0) B = 0; else if (B > 255) B = 255;
                            orow[xx] = Opaque | (R << 16) | (G << 8) | B;
                            if (((xx | yy) & 7) == 0)
                            {
                                lumSum += L;
                                lumCount++;
                            }
                        }
                    }
                }
                Luminance = lumCount > 0 ? lumSum / (255.0 * lumCount) : 0.3;
                bitmap.AddDirtyRect(new Int32Rect(0, 0, w, h));
            }
            finally
            {
                bitmap.Unlock();
            }
        }

        // For each output pixel, where to sample red, green and blue from.
        private void EnsureMap(int w, int h, int cw, int margin, double radius, double scale)
        {
            if (mapR != null && w == mapW && h == mapH && cw == mapCw && Math.Abs(radius - mapRadius) < 0.01 && scale == mapScale) return;
            mapW = w; mapH = h; mapCw = cw; mapRadius = radius; mapScale = scale;

            int n = w * h;
            if (mapR == null || mapR.Length < n)
            {
                mapR = new int[n];
                mapG = new int[n];
                mapB = new int[n];
            }
            int ch = h + 2 * margin;
            double hw = w / 2.0, hh = h / 2.0;
            double rr = Math.Min(radius, Math.Min(hw, hh));
            double rim = Math.Max(1, Math.Min(Settings.RimWidth * scale, Math.Min(hw, hh)));
            double strength = Settings.Refraction * scale;
            double ca = Settings.ChromaticAberration;

            int k = 0;
            for (int py = 0; py < h; py++)
            {
                double fy = py + 0.5;
                for (int px = 0; px < w; px++, k++)
                {
                    double fx = px + 0.5;
                    // Signed distance to the rounded-rectangle edge (negative inside).
                    double qx = Math.Abs(fx - hw) - (hw - rr), qy = Math.Abs(fy - hh) - (hh - rr);
                    double d, nx, ny;
                    if (qx > 0 && qy > 0)
                    {
                        double len = Math.Sqrt(qx * qx + qy * qy);
                        d = len - rr;
                        nx = qx / len;
                        ny = qy / len;
                    }
                    else if (qx > qy)
                    {
                        d = qx - rr; nx = 1; ny = 0;
                    }
                    else
                    {
                        d = qy - rr; nx = 0; ny = 1;
                    }
                    if (fx < hw) nx = -nx;
                    if (fy < hh) ny = -ny;

                    double t = -d / rim;
                    if (t < 0) t = 0;
                    if (t > 1) t = 1;
                    double u = 1 - t;
                    double disp = u * u * strength;

                    double bx = fx + margin, by = fy + margin;
                    mapR[k] = Index(bx + nx * disp * (1 + ca), by + ny * disp * (1 + ca), cw, ch);
                    mapG[k] = Index(bx + nx * disp, by + ny * disp, cw, ch);
                    mapB[k] = Index(bx + nx * disp * (1 - ca), by + ny * disp * (1 - ca), cw, ch);
                }
            }
        }

        private static int Index(double x, double y, int cw, int ch)
        {
            int ix = (int)x, iy = (int)y;
            if (ix < 0) ix = 0; else if (ix >= cw) ix = cw - 1;
            if (iy < 0) iy = 0; else if (iy >= ch) iy = ch - 1;
            return iy * cw + ix;
        }

        private static void BoxBlurH(int* src, int* dst, int w, int h, int r)
        {
            int mul = 65536 / (2 * r + 1);
            for (int y = 0; y < h; y++)
            {
                int* s = src + y * w;
                int* d = dst + y * w;
                int sr = 0, sg = 0, sb = 0;
                for (int i = -r; i <= r; i++)
                {
                    int p = s[i < 0 ? 0 : (i >= w ? w - 1 : i)];
                    sr += (p >> 16) & 255; sg += (p >> 8) & 255; sb += p & 255;
                }
                for (int x = 0; x < w; x++)
                {
                    d[x] = (((sr * mul) >> 16) << 16) | (((sg * mul) >> 16) << 8) | ((sb * mul) >> 16);
                    int po = s[x - r < 0 ? 0 : x - r];
                    int pi = s[x + r + 1 >= w ? w - 1 : x + r + 1];
                    sr += ((pi >> 16) & 255) - ((po >> 16) & 255);
                    sg += ((pi >> 8) & 255) - ((po >> 8) & 255);
                    sb += (pi & 255) - (po & 255);
                }
            }
        }

        private static void BoxBlurV(int* src, int* dst, int w, int h, int r)
        {
            int mul = 65536 / (2 * r + 1);
            for (int x = 0; x < w; x++)
            {
                int sr = 0, sg = 0, sb = 0;
                for (int i = -r; i <= r; i++)
                {
                    int p = src[(i < 0 ? 0 : (i >= h ? h - 1 : i)) * w + x];
                    sr += (p >> 16) & 255; sg += (p >> 8) & 255; sb += p & 255;
                }
                for (int y = 0; y < h; y++)
                {
                    dst[y * w + x] = (((sr * mul) >> 16) << 16) | (((sg * mul) >> 16) << 8) | ((sb * mul) >> 16);
                    int po = src[(y - r < 0 ? 0 : y - r) * w + x];
                    int pi = src[(y + r + 1 >= h ? h - 1 : y + r + 1) * w + x];
                    sr += ((pi >> 16) & 255) - ((po >> 16) & 255);
                    sg += ((pi >> 8) & 255) - ((po >> 8) & 255);
                    sb += (pi & 255) - (po & 255);
                }
            }
        }

        private void EnsureBitmap(int w, int h)
        {
            if (bitmap != null && bitmap.PixelWidth >= w && bitmap.PixelHeight >= h) return;
            int bw = Math.Max(w, bitmap == null ? 0 : bitmap.PixelWidth) + 32;
            int bh = Math.Max(h, bitmap == null ? 0 : bitmap.PixelHeight) + 32;
            bitmap = new WriteableBitmap(bw, bh, 96, 96, PixelFormats.Pbgra32, null);
        }

        public void Dispose()
        {
            stopping = true;
            wake.Set();
            if (worker != null) worker.Join(500);
            lock (sync)
            {
                Free(front);
                Free(back);
            }
        }
    }
}
