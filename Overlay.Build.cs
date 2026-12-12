using System;
using System.Windows;
using System.Windows.Controls;
using System.Windows.Media;
using System.Windows.Media.Effects;
using System.Windows.Shapes;

namespace MusicCapsule
{
    // Builds the capsule's layers (no XAML, so it compiles with the built-in
    // compiler). From the bottom up:
    //   shadow -> lens (the bent copy of the background) -> wash -> tint from
    //   the album art -> top sheen -> content -> double rim highlight.
    internal sealed partial class OverlayWindow
    {
        private Grid root, host, glass;
        private Border shadow, washLayer, tintLayer, sheen, rim, rimInner;
        private RectangleGeometry clip;
        private Rectangle lensRect;
        private ImageBrush lensBrush;
        private GradientStop tintStop0, tintStop1;

        private Grid mini, full;
        private ScaleTransform fullScale;
        private Border miniArt, fullArt;
        private TextBlock miniTitle, miniArtist, fullTitle, fullArtist, fullAlbum, timeNow, timeTotal, volPct;
        private TextBlock shuffleGlyph, repeatGlyph, volGlyph;
        private Equaliser eq;
        private GlassButton miniPlay, playButton, prevButton, nextButton, shuffleButton, repeatButton, openButton, volButton;
        private GlassSlider progress, volume;
        private Grid volRow;
        private Path sparkle;
        private ScaleTransform sparkleScale, hostScale;
        private DropShadowEffect shadowEffect;

        private static readonly Brush Smoked = Frozen(new SolidColorBrush(Color.FromArgb(205, 30, 30, 38)));

        private void BuildVisuals()
        {
            root = new Grid();
            host = new Grid();
            host.HorizontalAlignment = HorizontalAlignment.Center;
            host.VerticalAlignment = VerticalAlignment.Top;
            host.Margin = new Thickness(0, PadTop, 0, 0);
            // Used for the lift and stretch while dragging.
            host.RenderTransformOrigin = new Point(0.5, 0.5);
            hostScale = new ScaleTransform(1, 1);
            host.RenderTransform = hostScale;

            shadow = new Border();
            shadow.Margin = new Thickness(1);
            shadow.Background = Brushes.Black;
            shadowEffect = new DropShadowEffect { BlurRadius = 32, ShadowDepth = 10, Direction = 270, Opacity = 0.38, Color = Colors.Black };
            shadow.Effect = shadowEffect;
            shadow.IsHitTestVisible = false;

            glass = new Grid();
            clip = new RectangleGeometry();
            glass.Clip = clip;
            // Something must be hit-testable everywhere on the glass, or the
            // mouse would fall through gaps between controls.
            glass.Background = new SolidColorBrush(Color.FromArgb(1, 0, 0, 0));

            lensBrush = new ImageBrush();
            lensBrush.Stretch = Stretch.Fill;
            lensBrush.ViewboxUnits = BrushMappingMode.Absolute;
            lensBrush.AlignmentX = AlignmentX.Left;
            lensBrush.AlignmentY = AlignmentY.Top;
            lensRect = new Rectangle();
            lensRect.Fill = Smoked;
            lensRect.IsHitTestVisible = false;

            washLayer = Layer();
            washLayer.Background = Theme.Wash;

            var tint = new LinearGradientBrush();
            tint.StartPoint = new Point(0, 0.2);
            tint.EndPoint = new Point(1, 0.8);
            tintStop0 = new GradientStop(Color.FromArgb(70, 130, 110, 200), 0);
            tintStop1 = new GradientStop(Color.FromArgb(0, 130, 110, 200), 0.8);
            tint.GradientStops.Add(tintStop0);
            tint.GradientStops.Add(tintStop1);
            tintLayer = Layer();
            tintLayer.Background = tint;

            var sheenBrush = new LinearGradientBrush();
            sheenBrush.StartPoint = new Point(0, 0);
            sheenBrush.EndPoint = new Point(0, 1);
            sheenBrush.GradientStops.Add(new GradientStop(Color.FromArgb(62, 255, 255, 255), 0));
            sheenBrush.GradientStops.Add(new GradientStop(Color.FromArgb(10, 255, 255, 255), 0.45));
            sheenBrush.GradientStops.Add(new GradientStop(Color.FromArgb(0, 255, 255, 255), 0.6));
            sheenBrush.GradientStops.Add(new GradientStop(Color.FromArgb(16, 255, 255, 255), 1));
            sheenBrush.Freeze();
            sheen = Layer();
            sheen.Background = sheenBrush;

            // Outer rim: bright along the top where the light hits, fainter at
            // the sides, and a softer bounce of light along the bottom.
            var rimBrush = new LinearGradientBrush();
            rimBrush.StartPoint = new Point(0.2, 0);
            rimBrush.EndPoint = new Point(0.8, 1);
            rimBrush.GradientStops.Add(new GradientStop(Color.FromArgb(235, 255, 255, 255), 0));
            rimBrush.GradientStops.Add(new GradientStop(Color.FromArgb(60, 255, 255, 255), 0.35));
            rimBrush.GradientStops.Add(new GradientStop(Color.FromArgb(30, 255, 255, 255), 0.65));
            rimBrush.GradientStops.Add(new GradientStop(Color.FromArgb(150, 255, 255, 255), 1));
            rimBrush.Freeze();
            rim = Layer();
            rim.BorderThickness = new Thickness(1);
            rim.BorderBrush = rimBrush;

            // Inner rim, one pixel in, gives the edge some thickness.
            var innerBrush = new LinearGradientBrush();
            innerBrush.StartPoint = new Point(0, 0);
            innerBrush.EndPoint = new Point(0, 1);
            innerBrush.GradientStops.Add(new GradientStop(Color.FromArgb(70, 255, 255, 255), 0));
            innerBrush.GradientStops.Add(new GradientStop(Color.FromArgb(0, 255, 255, 255), 0.3));
            innerBrush.GradientStops.Add(new GradientStop(Color.FromArgb(0, 255, 255, 255), 0.75));
            innerBrush.GradientStops.Add(new GradientStop(Color.FromArgb(45, 255, 255, 255), 1));
            innerBrush.Freeze();
            rimInner = Layer();
            rimInner.Margin = new Thickness(1);
            rimInner.BorderThickness = new Thickness(1);
            rimInner.BorderBrush = innerBrush;

            mini = BuildMini();
            full = BuildFull();

            glass.Children.Add(lensRect);
            glass.Children.Add(washLayer);
            glass.Children.Add(tintLayer);
            glass.Children.Add(sheen);
            glass.Children.Add(mini);
            glass.Children.Add(full);
            glass.Children.Add(rimInner);
            glass.Children.Add(rim);

            host.Children.Add(shadow);
            host.Children.Add(glass);
            root.Children.Add(host);
            Content = root;
        }

        private Grid BuildMini()
        {
            var g = new Grid();
            g.Width = CapW;
            g.Height = CapH;
            g.HorizontalAlignment = HorizontalAlignment.Center;
            g.VerticalAlignment = VerticalAlignment.Top;
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            g.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });

            miniArt = ArtTile(32, 16);
            miniArt.Margin = new Thickness(7, 0, 0, 0);
            g.Children.Add(miniArt);

            var text = new StackPanel();
            text.VerticalAlignment = VerticalAlignment.Center;
            text.Margin = new Thickness(10, 0, 8, 1);
            miniTitle = Theme.Label(13, FontWeights.SemiBold, Theme.Fg);
            miniArtist = Theme.Label(11, FontWeights.Normal, Theme.Fg2);
            text.Children.Add(miniTitle);
            text.Children.Add(miniArtist);
            text.IsHitTestVisible = false;
            Grid.SetColumn(text, 1);
            g.Children.Add(text);

            eq = new Equaliser();
            eq.Margin = new Thickness(0, 0, 10, 0);
            Grid.SetColumn(eq, 2);
            g.Children.Add(eq);

            miniPlay = new GlassButton(Theme.PlayIcon(11), 32, true);
            miniPlay.Margin = new Thickness(0, 0, 7, 0);
            miniPlay.VerticalAlignment = VerticalAlignment.Center;
            Grid.SetColumn(miniPlay, 3);
            g.Children.Add(miniPlay);
            return g;
        }

        private Grid BuildFull()
        {
            var outer = new Grid();
            outer.Width = ExpW;
            outer.Height = ExpH;
            outer.HorizontalAlignment = HorizontalAlignment.Center;
            outer.VerticalAlignment = VerticalAlignment.Top;
            outer.RenderTransformOrigin = new Point(0.5, 0);
            fullScale = new ScaleTransform(1, 1);
            outer.RenderTransform = fullScale;

            var g = new Grid();
            g.Margin = new Thickness(16, 16, 16, 14);
            foreach (double h in new double[] { 64, 12, 18, 14, 52, 4, 20 })
                g.RowDefinitions.Add(new RowDefinition { Height = new GridLength(h) });
            outer.Children.Add(g);

            // Row 0: cover, titles, open-app button
            var top = new Grid();
            top.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            top.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            top.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            fullArt = ArtTile(64, 14);
            fullArt.Effect = new DropShadowEffect { BlurRadius = 14, ShadowDepth = 3, Direction = 270, Opacity = 0.35 };
            top.Children.Add(fullArt);

            var titles = new StackPanel();
            titles.VerticalAlignment = VerticalAlignment.Center;
            titles.Margin = new Thickness(13, 0, 6, 0);
            titles.IsHitTestVisible = false;
            fullTitle = Theme.Label(16, FontWeights.SemiBold, Theme.Fg);
            fullArtist = Theme.Label(13, FontWeights.Normal, Theme.Fg2);
            fullArtist.Margin = new Thickness(0, 1, 0, 0);
            fullAlbum = Theme.Label(11.5, FontWeights.Normal, Theme.Fg2);
            fullAlbum.Opacity = 0.8;
            titles.Children.Add(fullTitle);
            titles.Children.Add(fullArtist);
            titles.Children.Add(fullAlbum);
            Grid.SetColumn(titles, 1);
            top.Children.Add(titles);

            openButton = new GlassButton(Theme.Glyph(Theme.GlyphOpen, 12), 28, false);
            openButton.VerticalAlignment = VerticalAlignment.Top;
            openButton.ToolTip = "Open Spotify";
            Grid.SetColumn(openButton, 2);
            top.Children.Add(openButton);
            g.Children.Add(top);

            // Rows 2-3: progress and times
            progress = new GlassSlider();
            Grid.SetRow(progress, 2);
            g.Children.Add(progress);

            var times = new Grid();
            times.IsHitTestVisible = false;
            timeNow = Theme.Label(11, FontWeights.Normal, Theme.Fg2);
            timeTotal = Theme.Label(11, FontWeights.Normal, Theme.Fg2);
            timeTotal.HorizontalAlignment = HorizontalAlignment.Right;
            times.Children.Add(timeNow);
            times.Children.Add(timeTotal);
            times.Margin = new Thickness(0, -3, 0, 0);
            Grid.SetRow(times, 3);
            g.Children.Add(times);

            // Row 4: transport controls
            var controls = new StackPanel();
            controls.Orientation = Orientation.Horizontal;
            controls.HorizontalAlignment = HorizontalAlignment.Center;
            controls.VerticalAlignment = VerticalAlignment.Center;
            shuffleGlyph = Theme.Glyph(Theme.GlyphShuffle, 15);
            repeatGlyph = Theme.Glyph(Theme.GlyphRepeatAll, 15);
            // Shuffle glyph plus a small four-point star that appears for
            // Smart Shuffle, like Spotify's own icon.
            var shuffleContent = new Grid();
            shuffleContent.Children.Add(shuffleGlyph);
            sparkle = new Path();
            sparkle.Data = Geometry.Parse("M 4,0 C 4.4,2.6 5.4,3.6 8,4 C 5.4,4.4 4.4,5.4 4,8 C 3.6,5.4 2.6,4.4 0,4 C 2.6,3.6 3.6,2.6 4,0 Z");
            sparkle.Fill = Theme.Fg;
            sparkle.Stretch = Stretch.Uniform;
            sparkle.Width = 8;
            sparkle.Height = 8;
            sparkle.HorizontalAlignment = HorizontalAlignment.Center;
            sparkle.VerticalAlignment = VerticalAlignment.Center;
            sparkle.Margin = new Thickness(17, -15, 0, 0);
            sparkle.Opacity = 0;
            sparkle.IsHitTestVisible = false;
            sparkle.RenderTransformOrigin = new Point(0.5, 0.5);
            sparkleScale = new ScaleTransform(0.2, 0.2);
            sparkle.RenderTransform = sparkleScale;
            shuffleContent.Children.Add(sparkle);
            shuffleButton = new GlassButton(shuffleContent, 34, false);
            prevButton = new GlassButton(Theme.PreviousIcon(15), 42, false);
            playButton = new GlassButton(Theme.PlayIcon(16), 50, true);
            nextButton = new GlassButton(Theme.NextIcon(15), 42, false);
            repeatButton = new GlassButton(repeatGlyph, 34, false);
            shuffleButton.ToolTip = "Shuffle";
            repeatButton.ToolTip = "Repeat";
            foreach (var b in new[] { shuffleButton, prevButton, playButton, nextButton, repeatButton })
            {
                b.Margin = new Thickness(7, 0, 7, 0);
                b.VerticalAlignment = VerticalAlignment.Center;
                controls.Children.Add(b);
            }
            Grid.SetRow(controls, 4);
            g.Children.Add(controls);

            // Row 6: Spotify's own volume (the volume mixer entry)
            volRow = new Grid();
            volRow.ColumnDefinitions.Add(new ColumnDefinition { Width = GridLength.Auto });
            volRow.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(1, GridUnitType.Star) });
            volRow.ColumnDefinitions.Add(new ColumnDefinition { Width = new GridLength(34) });
            volGlyph = Theme.Glyph(Theme.VolumeGlyph(1, false), 13);
            volButton = new GlassButton(volGlyph, 24, false);
            volButton.ToolTip = "Mute Spotify";
            volRow.Children.Add(volButton);
            volume = new GlassSlider();
            volume.Margin = new Thickness(6, 0, 6, 0);
            Grid.SetColumn(volume, 1);
            volRow.Children.Add(volume);
            volPct = Theme.Label(11, FontWeights.Normal, Theme.Fg2);
            volPct.VerticalAlignment = VerticalAlignment.Center;
            volPct.HorizontalAlignment = HorizontalAlignment.Right;
            Grid.SetColumn(volPct, 2);
            volRow.Children.Add(volPct);
            Grid.SetRow(volRow, 6);
            g.Children.Add(volRow);

            return outer;
        }

        private static Border Layer()
        {
            var b = new Border();
            b.IsHitTestVisible = false;
            return b;
        }

        private static Border ArtTile(double size, double radius)
        {
            var b = new Border();
            b.Width = size;
            b.Height = size;
            b.CornerRadius = new CornerRadius(radius);
            b.VerticalAlignment = VerticalAlignment.Center;
            b.Cursor = System.Windows.Input.Cursors.Hand;
            b.ToolTip = "Open Spotify";
            return b;
        }

        private static Brush Placeholder()
        {
            var g = new LinearGradientBrush();
            g.StartPoint = new Point(0, 0);
            g.EndPoint = new Point(1, 1);
            g.GradientStops.Add(new GradientStop(Color.FromRgb(126, 87, 255), 0));
            g.GradientStops.Add(new GradientStop(Color.FromRgb(255, 93, 143), 1));
            g.Freeze();
            return g;
        }

        private static Brush Frozen(SolidColorBrush b)
        {
            b.Freeze();
            return b;
        }
    }
}
