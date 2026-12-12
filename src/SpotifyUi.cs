using System;
using System.Diagnostics;
using System.Threading;
using System.Windows.Automation;

namespace MusicCapsule
{
    // Smart Shuffle isn't part of Windows' media controls (they only know
    // shuffle on/off), so this reads and drives Spotify's own shuffle button
    // through Windows accessibility (UI Automation), the same interface screen
    // readers use. Nothing is clicked with the mouse and Spotify doesn't need
    // to be in front.
    //
    // Spotify labels the button with what pressing it would do:
    //   "Enable Shuffle for ..."        shuffle is off
    //   "Enable Smart Shuffle for ..."  shuffle is on, Smart Shuffle available
    //   "Disable Shuffle for ..."       shuffle is on, no Smart Shuffle here
    //   "Disable Smart Shuffle for ..." Smart Shuffle is on
    // These are the English labels; with Spotify in another language this
    // quietly does nothing and the capsule falls back to plain shuffle.
    //
    // Call from a background thread: the first look can take a moment.
    internal static class SpotifyUi
    {
        public const int Unknown = -1, Off = 0, On = 1, Smart = 2;

        private static readonly object sync = new object();

        // Optional step-by-step trace, for troubleshooting.
        public static Action<string> Trace = null;

        private static void Note(string message)
        {
            var t = Trace;
            if (t != null) t(DateTime.Now.ToString("HH:mm:ss.fff") + "  " + message);
        }
        private static AutomationElement cachedButton, cachedWindow;

        public static int ReadShuffle(out bool smartAvailable)
        {
            smartAvailable = false;
            lock (sync)
            {
                var button = ShuffleButton();
                if (button == null) return Unknown;
                string name;
                try
                {
                    name = button.Current.Name ?? "";
                }
                catch (Exception)
                {
                    cachedButton = null;
                    return Unknown;
                }
                if (name.StartsWith("Disable Smart Shuffle", StringComparison.OrdinalIgnoreCase))
                {
                    smartAvailable = true;
                    return Smart;
                }
                if (name.StartsWith("Enable Smart Shuffle", StringComparison.OrdinalIgnoreCase))
                {
                    smartAvailable = true;
                    return On;
                }
                if (name.StartsWith("Disable Shuffle", StringComparison.OrdinalIgnoreCase)) return On;
                if (name.StartsWith("Enable Shuffle", StringComparison.OrdinalIgnoreCase)) return Off;
                return Unknown;
            }
        }

        // Presses Spotify's shuffle button, which moves it on one step, the
        // same as clicking it: off -> shuffle -> Smart Shuffle -> off.
        //
        // While Spotify is showing its one-off "Smart Shuffle is new" pop-up,
        // the button opens a small menu instead. Then, if `wanted` is Smart,
        // Smart Shuffle is picked from the menu.
        //
        // Returns false if neither worked, so the caller can use Windows'
        // media controls for plain on/off instead.
        public static bool PressShuffle(int wanted)
        {
            lock (sync)
            {
                var button = ShuffleButton();
                if (button == null)
                {
                    Note("shuffle button not found");
                    return false;
                }
                try
                {
                    Note("button: '" + button.Current.Name + "'");
                    object pattern;
                    if (button.TryGetCurrentPattern(InvokePattern.Pattern, out pattern))
                    {
                        ((InvokePattern)pattern).Invoke();
                        Note("pressed the button");
                        return true;
                    }
                    if (wanted != Smart || !button.TryGetCurrentPattern(ExpandCollapsePattern.Pattern, out pattern))
                    {
                        Note("button can't be pressed for this step");
                        return false;
                    }
                    ((ExpandCollapsePattern)pattern).Expand();
                    Note("asked the button to open its menu");

                    var root = cachedWindow ?? WindowOf(button);
                    var radio = new AndCondition(
                        new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.RadioButton),
                        new PropertyCondition(AutomationElement.NameProperty, "Smart Shuffle"));
                    // The menu takes a moment to appear.
                    for (int i = 0; i < 15; i++)
                    {
                        var option = root.FindFirst(TreeScope.Descendants, radio);
                        if (option != null)
                        {
                            Note("found the Smart Shuffle option on look " + (i + 1));
                            object invoke;
                            if (option.TryGetCurrentPattern(InvokePattern.Pattern, out invoke))
                            {
                                ((InvokePattern)invoke).Invoke();
                                Note("chose Smart Shuffle");
                                return true;
                            }
                            Note("option can't be invoked");
                            return false;
                        }
                        Thread.Sleep(40);
                    }
                    Note("menu option never appeared");
                }
                catch (Exception ex)
                {
                    cachedButton = null;
                    Program.Log(ex);
                }
                return false;
            }
        }

        private static AutomationElement WindowOf(AutomationElement element)
        {
            var walker = TreeWalker.ControlViewWalker;
            AutomationElement current = element, parent;
            while ((parent = walker.GetParent(current)) != null && parent != AutomationElement.RootElement) current = parent;
            return current;
        }

        private static AutomationElement ShuffleButton()
        {
            if (cachedButton != null)
            {
                try
                {
                    string name = cachedButton.Current.Name ?? "";
                    if (name.IndexOf("Shuffle", StringComparison.OrdinalIgnoreCase) >= 0) return cachedButton;
                }
                catch (Exception)
                {
                }
                cachedButton = null;
            }

            Process[] procs;
            try
            {
                procs = Process.GetProcessesByName("Spotify");
            }
            catch (Exception)
            {
                return null;
            }
            var buttons = new PropertyCondition(AutomationElement.ControlTypeProperty, ControlType.Button);
            foreach (var p in procs)
            {
                try
                {
                    IntPtr hwnd = p.MainWindowHandle;
                    if (hwnd == IntPtr.Zero) continue;
                    var window = AutomationElement.FromHandle(hwnd);
                    // Spotify builds its accessibility tree the first time
                    // something asks, so the first search can come back empty.
                    for (int attempt = 0; attempt < 2 && cachedButton == null; attempt++)
                    {
                        foreach (AutomationElement b in window.FindAll(TreeScope.Descendants, buttons))
                        {
                            string name = b.Current.Name ?? "";
                            if ((name.StartsWith("Enable ", StringComparison.OrdinalIgnoreCase) || name.StartsWith("Disable ", StringComparison.OrdinalIgnoreCase))
                                && name.IndexOf("Shuffle", StringComparison.OrdinalIgnoreCase) >= 0)
                            {
                                cachedButton = b;
                                cachedWindow = window;
                                break;
                            }
                        }
                        if (cachedButton == null && attempt == 0) Thread.Sleep(600);
                    }
                }
                catch (Exception)
                {
                }
                finally
                {
                    p.Dispose();
                }
                if (cachedButton != null) break;
            }
            return cachedButton;
        }
    }
}
