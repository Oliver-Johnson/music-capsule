using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Input;
using System.Windows.Media;
using System.Windows.Media.Animation;
using System.Windows.Media.Imaging;
using System.Windows.Shapes;

namespace MusicCapsule
{
    // Shared colours and fonts. The foreground flips between white and near
    // black depending on how bright the background behind the glass is.
    internal static class Theme
    {
        public static readonly FontFamily Text = new FontFamily("Segoe UI Variable Text, Segoe UI");
        public static readonly FontFamily Display = new FontFamily("Segoe UI Variable Display, Segoe UI");
        public static readonly FontFamily Icons = new FontFamily("Segoe Fluent Icons, Segoe MDL2 Assets");

        public static readonly SolidColorBrush Fg = new SolidColorBrush(Colors.White);
        public static readonly SolidColorBrush Fg2 = new SolidColorBrush(Color.FromArgb(185, 255, 255, 255));
        public static readonly SolidColorBrush Track = new SolidColorBrush(Color.FromArgb(70, 255, 255, 255));
        public static readonly SolidColorBrush Wash = new SolidColorBrush(Color.FromArgb(34, 0, 0, 0));
        public static readonly SolidColorBrush Bead = new SolidColorBrush(Color.FromArgb(52, 255, 255, 255));

        public static bool DarkText { get; private set; }

        public static readonly string GlyphShuffle = G(0xE8B1);
        public static readonly string GlyphRepeatAll = G(0xE8EE);
        public static readonly string GlyphRepeatOne = G(0xE8ED);
        public static readonly string GlyphMute = G(0xE74F);
        public static readonly string GlyphOpen = G(0xE8A7);
        public static readonly string GlyphMusic = G(0xE8D6);

        // Icon-font characters, built from their codes so the source stays plain ASCII.
        private static string G(int code) { return ((char)code).ToString(); }

        public static string VolumeGlyph(double level, bool muted)
        {
            if (muted || level <= 0.001) return GlyphMute;
            if (level < 0.34) return G(0xE993);
            if (level < 0.67) return G(0xE994);
            return G(0xE995);
        }

        public static void SetDarkText(bool dark)
        {
            if (dark == DarkText) return;
            DarkText = dark;
            Color ink = dark ? Color.FromRgb(20, 20, 24) : Colors.White;
            Animate(Fg, ink);
            Animate(Fg2, Color.FromArgb(dark ? (byte)160 : (byte)185, ink.R, ink.G, ink.B));
            Animate(Track, Color.FromArgb(dark ? (byte)40 : (byte)70, ink.R, ink.G, ink.B));
            // Calm whatever is behind so the text reads clearly: a milky wash
            // under dark text, a slight smoky one under white text.
            Animate(Wash, dark ? Color.FromArgb(70, 255, 255, 255) : Color.FromArgb(34, 0, 0, 0));
            Animate(Bead, dark ? Color.FromArgb(22, 0, 0, 0) : Color.FromArgb(52, 255, 255, 255));
        }

        private static void Animate(SolidColorBrush brush, Color to)
        {
            brush.BeginAnimation(SolidColorBrush.ColorProperty, new ColorAnimation(to, TimeSpan.FromMilliseconds(350)));
        }

        public static TextBlock Label(double size, FontWeight weight, Brush brush)
        {
            var t = new TextBlock();
            t.FontFamily = size >= 15 ? Display : Text;
            t.FontSize = size;
            t.FontWeight = weight;
            t.Foreground = brush;
            t.TextTrimming = TextTrimming.CharacterEllipsis;
            t.TextWrapping = TextWrapping.NoWrap;
            TextOptions.SetTextFormattingMode(t, TextFormattingMode.Display);
            return t;
        }

        public static TextBlock Glyph(string glyph, double size)
        {
            var t = new TextBlock();
            t.Text = glyph;
            t.FontFamily = Icons;
            t.FontSize = size;
            t.Foreground = Fg;
            t.HorizontalAlignment = HorizontalAlignment.Center;
            t.VerticalAlignment = VerticalAlignment.Center;
            return t;
        }

        // Play, pause, next and previous are drawn as shapes rather than font
        // glyphs so they are solid and slightly rounded.
        public static FrameworkElement PlayIcon(double size)
        {
            var p = new Path();
            p.Data = Geometry.Parse("M 1,0 L 1,12 L 11,6 Z");
            return Shape(p, size);
        }

        public static FrameworkElement PauseIcon(double size)
        {
            var p = new Path();
            p.Data = Geometry.Parse("M 1.5,0.5 H 4 V 11.5 H 1.5 Z M 8,0.5 H 10.5 V 11.5 H 8 Z");
            return Shape(p, size);
        }

        public static FrameworkElement NextIcon(double size)
        {
            var p = new Path();
            p.Data = Geometry.Parse("M 0.5,0.5 L 0.5,11.5 L 8.5,6 Z M 10,0.5 H 11.5 V 11.5 H 10 Z");
            return Shape(p, size);
        }

        public static FrameworkElement PreviousIcon(double size)
        {
            var p = new Path();
            p.Data = Geometry.Parse("M 11.5,0.5 L 11.5,11.5 L 3.5,6 Z M 0.5,0.5 H 2 V 11.5 H 0.5 Z");
            return Shape(p, size);
        }

        private static FrameworkElement Shape(Path p, double size)
        {
            p.Fill = Fg;
            p.Stroke = Fg;
            p.StrokeThickness = 1.4;
            p.StrokeLineJoin = PenLineJoin.Round;
            p.Stretch = Stretch.Uniform;
            p.Width = size;
            p.Height = size;
            p.HorizontalAlignment = HorizontalAlignment.Center;
            p.VerticalAlignment = VerticalAlignment.Center;
            return p;
        }
    }

    // A round glass button that squishes when pressed and springs back.
    internal sealed class GlassButton : Border
    {
        public event Action Click;

        private readonly ScaleTransform scale = new ScaleTransform(1, 1);
        private readonly SolidColorBrush hover = new SolidColorBrush(Color.FromArgb(1, 255, 255, 255));
        private readonly Border content;
        private bool pressed;
        private bool dimmed;
        private bool active = true;

        public GlassButton(UIElement child, double size, bool prominent)
        {
            Width = size;
            Height = size;
            CornerRadius = new CornerRadius(size / 2);
            Cursor = Cursors.Hand;
            RenderTransformOrigin = new Point(0.5, 0.5);
            RenderTransform = scale;
            Background = hover;

            content = new Border();
            content.CornerRadius = new CornerRadius(size / 2);
            content.Child = child;
            if (prominent)
            {
                // A small glass bead of its own: lighter fill and a bright top rim.
                content.Background = Theme.Bead;
                content.BorderThickness = new Thickness(1);
                var rim = new LinearGradientBrush();
                rim.StartPoint = new Point(0, 0);
                rim.EndPoint = new Point(0, 1);
                rim.GradientStops.Add(new GradientStop(Color.FromArgb(200, 255, 255, 255), 0));
                rim.GradientStops.Add(new GradientStop(Color.FromArgb(30, 255, 255, 255), 0.55));
                rim.GradientStops.Add(new GradientStop(Color.FromArgb(90, 255, 255, 255), 1));
                content.BorderBrush = rim;
            }
            Child = content;

            MouseEnter += delegate { FadeHover(true); };
            MouseLeave += delegate { FadeHover(false); };
            MouseLeftButtonDown += OnDown;
            MouseLeftButtonUp += OnUp;
            LostMouseCapture += delegate { if (pressed) { pressed = false; Spring(1); } };
        }

        public void SetContent(UIElement child)
        {
            SetContent(child, false);
        }

        // With animate, the new icon pops in (play <-> pause).
        public void SetContent(UIElement child, bool animate)
        {
            content.Child = child;
            var fe = child as FrameworkElement;
            if (!animate || fe == null) return;
            var s = new ScaleTransform(0.5, 0.5);
            fe.RenderTransformOrigin = new Point(0.5, 0.5);
            fe.RenderTransform = s;
            var grow = new DoubleAnimation(0.5, 1, TimeSpan.FromMilliseconds(300));
            grow.EasingFunction = new BackEase { Amplitude = 0.5, EasingMode = EasingMode.EaseOut };
            s.BeginAnimation(ScaleTransform.ScaleXProperty, grow);
            s.BeginAnimation(ScaleTransform.ScaleYProperty, grow);
            fe.BeginAnimation(OpacityProperty, new DoubleAnimation(0, 1, TimeSpan.FromMilliseconds(140)));
        }

        // Shuffle and repeat show whether they're on by being fully or half opaque.
        public bool IsOn
        {
            get { return active; }
            set { active = value; UpdateOpacity(); }
        }

        public bool Dimmed
        {
            get { return dimmed; }
            set { dimmed = value; UpdateOpacity(); }
        }

        private void UpdateOpacity()
        {
            Opacity = dimmed ? 0.3 : (active ? 1.0 : 0.5);
        }

        private void FadeHover(bool on)
        {
            Color c = Theme.DarkText ? Color.FromArgb(on ? (byte)26 : (byte)1, 0, 0, 0) : Color.FromArgb(on ? (byte)40 : (byte)1, 255, 255, 255);
            hover.BeginAnimation(SolidColorBrush.ColorProperty, new ColorAnimation(c, TimeSpan.FromMilliseconds(160)));
        }

        private void OnDown(object sender, MouseButtonEventArgs e)
        {
            e.Handled = true;
            pressed = true;
            CaptureMouse();
            var a = new DoubleAnimation(0.84, TimeSpan.FromMilliseconds(90));
            a.EasingFunction = new QuadraticEase { EasingMode = EasingMode.EaseOut };
            scale.BeginAnimation(ScaleTransform.ScaleXProperty, a);
            scale.BeginAnimation(ScaleTransform.ScaleYProperty, a);
        }

        private void OnUp(object sender, MouseButtonEventArgs e)
        {
            e.Handled = true;
            if (!pressed) return;
            pressed = false;
            ReleaseMouseCapture();
            Spring(1);
            Point p = e.GetPosition(this);
            if (p.X >= 0 && p.Y >= 0 && p.X <= ActualWidth && p.Y <= ActualHeight && !dimmed && Click != null) Click();
        }

        private void Spring(double to)
        {
            var a = new DoubleAnimation(to, TimeSpan.FromMilliseconds(520));
            a.EasingFunction = new ElasticEase { Oscillations = 2, Springiness = 6, EasingMode = EasingMode.EaseOut };
            scale.BeginAnimation(ScaleTransform.ScaleXProperty, a);
            scale.BeginAnimation(ScaleTransform.ScaleYProperty, a);
        }
    }

    // A thin glass slider. The track thickens and a knob appears on hover.
    internal sealed class GlassSlider : Grid
    {
        public event Action<double> Dragging;
        public event Action<double> Committed;

        private readonly Border track = new Border();
        private readonly Border fill = new Border();
        private readonly Ellipse knob = new Ellipse();
        private double value;
        private bool dragging;

        public GlassSlider()
        {
            Height = 18;
            Background = new SolidColorBrush(Color.FromArgb(1, 0, 0, 0));
            Cursor = Cursors.Hand;

            track.Height = 4;
            track.CornerRadius = new CornerRadius(2);
            track.Background = Theme.Track;
            track.VerticalAlignment = VerticalAlignment.Center;

            fill.Height = 4;
            fill.CornerRadius = new CornerRadius(2);
            fill.Background = Theme.Fg;
            fill.HorizontalAlignment = HorizontalAlignment.Left;
            fill.VerticalAlignment = VerticalAlignment.Center;

            knob.Width = 12;
            knob.Height = 12;
            knob.Fill = Theme.Fg;
            knob.HorizontalAlignment = HorizontalAlignment.Left;
            knob.VerticalAlignment = VerticalAlignment.Center;
            knob.Opacity = 0;
            knob.IsHitTestVisible = false;
            knob.Effect = new System.Windows.Media.Effects.DropShadowEffect { BlurRadius = 6, ShadowDepth = 1, Opacity = 0.35 };

            Children.Add(track);
            Children.Add(fill);
            Children.Add(knob);

            SizeChanged += delegate { Layout(); };
            MouseEnter += delegate { Grow(true); };
            MouseLeave += delegate { if (!dragging) Grow(false); };
            MouseLeftButtonDown += (s, e) =>
            {
                e.Handled = true;
                dragging = true;
                CaptureMouse();
                SetFromMouse(e.GetPosition(this));
                if (Dragging != null) Dragging(value);
            };
            MouseMove += (s, e) =>
            {
                if (!dragging) return;
                SetFromMouse(e.GetPosition(this));
                if (Dragging != null) Dragging(value);
            };
            MouseLeftButtonUp += (s, e) =>
            {
                e.Handled = true;
                if (!dragging) return;
                dragging = false;
                ReleaseMouseCapture();
                if (!IsMouseOver) Grow(false);
                if (Committed != null) Committed(value);
            };
            LostMouseCapture += delegate { dragging = false; };
        }

        public bool IsDragging { get { return dragging; } }

        public double Value
        {
            get { return value; }
            set
            {
                if (dragging) return;
                this.value = Clamp(value);
                Layout();
            }
        }

        private void SetFromMouse(Point p)
        {
            double w = ActualWidth;
            value = w > 0 ? Clamp(p.X / w) : 0;
            Layout();
        }

        private void Layout()
        {
            double w = ActualWidth;
            fill.Width = Math.Max(0, value * w);
            knob.Margin = new Thickness(value * w - knob.Width / 2, 0, 0, 0);
        }

        private void Grow(bool on)
        {
            double h = on ? 6 : 4;
            var dur = TimeSpan.FromMilliseconds(180);
            track.BeginAnimation(HeightProperty, new DoubleAnimation(h, dur));
            fill.BeginAnimation(HeightProperty, new DoubleAnimation(h, dur));
            track.CornerRadius = fill.CornerRadius = new CornerRadius(h / 2);
            knob.BeginAnimation(OpacityProperty, new DoubleAnimation(on ? 1 : 0, dur));
        }

        private static double Clamp(double v)
        {
            return v < 0 ? 0 : (v > 1 ? 1 : v);
        }
    }

    // Four little bars that bounce while music plays.
    internal sealed class Equaliser : StackPanel
    {
        private readonly ScaleTransform[] bars = new ScaleTransform[4];
        private static readonly double[] periods = { 0.42, 0.57, 0.36, 0.5 };
        private static readonly double[] peaks = { 0.9, 1.0, 0.75, 0.95 };
        private bool? playing;

        public Equaliser()
        {
            Orientation = Orientation.Horizontal;
            Height = 14;
            VerticalAlignment = VerticalAlignment.Center;
            IsHitTestVisible = false;
            for (int i = 0; i < bars.Length; i++)
            {
                var r = new Rectangle();
                r.Width = 3;
                r.Height = 14;
                r.RadiusX = r.RadiusY = 1.5;
                r.Fill = Theme.Fg;
                r.Margin = new Thickness(1, 0, 1, 0);
                r.RenderTransformOrigin = new Point(0.5, 1);
                bars[i] = new ScaleTransform(1, 0.25);
                r.RenderTransform = bars[i];
                Children.Add(r);
            }
        }

        public void SetPlaying(bool on)
        {
            if (playing.HasValue && playing.Value == on) return;
            playing = on;
            for (int i = 0; i < bars.Length; i++)
            {
                if (on)
                {
                    var a = new DoubleAnimation(0.2, peaks[i], TimeSpan.FromSeconds(periods[i]));
                    a.AutoReverse = true;
                    a.RepeatBehavior = RepeatBehavior.Forever;
                    a.BeginTime = TimeSpan.FromSeconds(-i * 0.13);
                    a.EasingFunction = new SineEase { EasingMode = EasingMode.EaseInOut };
                    // Every frame of a transparent window costs CPU, and the
                    // bars look just as lively at a lower frame rate.
                    Timeline.SetDesiredFrameRate(a, 15);
                    bars[i].BeginAnimation(ScaleTransform.ScaleYProperty, a);
                }
                else
                {
                    bars[i].BeginAnimation(ScaleTransform.ScaleYProperty, new DoubleAnimation(0.22, TimeSpan.FromMilliseconds(300)));
                }
            }
        }
    }

    internal static class ArtTools
    {
        public static BitmapSource Decode(byte[] bytes)
        {
            if (bytes == null || bytes.Length == 0) return null;
            try
            {
                var bi = new BitmapImage();
                bi.BeginInit();
                bi.CacheOption = BitmapCacheOption.OnLoad;
                bi.StreamSource = new System.IO.MemoryStream(bytes);
                bi.DecodePixelWidth = 192;
                bi.EndInit();
                bi.Freeze();
                return bi;
            }
            catch (Exception ex)
            {
                Program.Log(ex);
                return null;
            }
        }

        // The colour the glass is tinted with: an average that favours vivid
        // pixels, so a mostly grey cover with a red logo comes out red.
        public static Color Dominant(BitmapSource src)
        {
            try
            {
                var small = new FormatConvertedBitmap(
                    new TransformedBitmap(src, new ScaleTransform(24.0 / src.PixelWidth, 24.0 / src.PixelHeight)),
                    PixelFormats.Bgra32, null, 0);
                int w = small.PixelWidth, h = small.PixelHeight;
                var px = new byte[w * h * 4];
                small.CopyPixels(px, w * 4, 0);
                double r = 0, g = 0, b = 0, total = 0;
                for (int i = 0; i < px.Length; i += 4)
                {
                    double B = px[i], G = px[i + 1], R = px[i + 2];
                    double max = Math.Max(R, Math.Max(G, B)), min = Math.Min(R, Math.Min(G, B));
                    double sat = max <= 0 ? 0 : (max - min) / max;
                    double weight = 0.03 + sat * sat * (max / 255.0);
                    r += R * weight; g += G * weight; b += B * weight; total += weight;
                }
                return Color.FromRgb((byte)(r / total), (byte)(g / total), (byte)(b / total));
            }
            catch (Exception)
            {
                return Color.FromRgb(120, 120, 140);
            }
        }
    }
}
