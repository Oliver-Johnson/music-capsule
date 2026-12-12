"""Tests for the parts of the Linux capsule that don't need GTK or D-Bus.
Run from the repo folder with:  python3 -m unittest discover -s linux/tests
"""

import os
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))

from musiccapsule import autostart, motion, settings, state, volume  # noqa: E402


class FakePlayer:
    def __init__(self, names, playing, last_active):
        self.names = names
        self.playing = playing
        self.last_active = last_active


class ChoosingPlayers(unittest.TestCase):
    def setUp(self):
        self.spotify = FakePlayer(["spotify", "Spotify"], False, 1)
        self.firefox = FakePlayer(["firefox", "Mozilla Firefox"], False, 2)
        self.vlc = FakePlayer(["vlc", "VLC media player"], False, 3)

    def choose(self, follow=True, preferred="Spotify"):
        return state.choose_player([self.spotify, self.firefox, self.vlc], preferred, follow)

    def test_preferred_app_playing_wins(self):
        self.spotify.playing = self.firefox.playing = True
        self.assertIs(self.choose(), self.spotify)

    def test_other_app_playing_beats_preferred_paused(self):
        self.firefox.playing = True
        self.assertIs(self.choose(), self.firefox)

    def test_latest_of_several_playing_apps(self):
        self.firefox.playing = self.vlc.playing = True
        self.assertIs(self.choose(), self.vlc)

    def test_preferred_paused_when_nothing_plays(self):
        self.assertIs(self.choose(), self.spotify)

    def test_only_preferred_when_not_following_others(self):
        self.firefox.playing = True
        self.assertIs(self.choose(follow=False), self.spotify)
        self.assertIsNone(state.choose_player([self.firefox], "Spotify", False))

    def test_most_recent_without_preferred_app(self):
        self.assertIs(state.choose_player([self.firefox, self.vlc], "Spotify", True), self.vlc)

    def test_matching_ignores_case_and_empty(self):
        self.assertTrue(state.matches(["org.mpris.MediaPlayer2.SPOTIFY"], "spotify"))
        self.assertFalse(state.matches(["spotify"], ""))


class MediaStateTests(unittest.TestCase):
    def test_position_runs_on_while_playing(self):
        st = state.MediaState()
        st.duration = 100
        st.position = 10
        st.position_at = 50.0
        st.is_playing = True
        self.assertAlmostEqual(st.current_position(55.0), 15)
        st.is_playing = False
        self.assertAlmostEqual(st.current_position(55.0), 10)

    def test_position_stays_within_the_song(self):
        st = state.MediaState()
        st.duration = 20
        st.position = 15
        st.position_at = 0.0
        st.is_playing = True
        self.assertEqual(st.current_position(100.0), 20)
        st.position = -5
        st.is_playing = False
        self.assertEqual(st.current_position(1.0), 0)

    def test_clear_keeps_art_changing(self):
        st = state.MediaState()
        st.title = "Song"
        st.art_version = 4
        st.clear()
        self.assertEqual(st.title, "")
        self.assertEqual(st.art_version, 5)

    def test_expectation_holds_until_confirmed_or_expired(self):
        e = state.Expectation()
        e.expect(True, 2.5, now=10.0)
        self.assertTrue(e.filter(False, True, now=11.0))   # old report ignored
        self.assertTrue(e.filter(True, True, now=11.5))    # confirmed
        self.assertFalse(e.filter(False, True, now=12.0))  # now believed

    def test_expectation_expires(self):
        e = state.Expectation()
        e.expect(True, 2.5, now=10.0)
        self.assertFalse(e.filter(False, True, now=13.0))

    def test_repeat_order(self):
        self.assertEqual([state.next_repeat(r) for r in (0, 2, 1)], [2, 1, 0])

    def test_format_time(self):
        self.assertEqual(state.format_time(0), "0:00")
        self.assertEqual(state.format_time(65.9), "1:05")
        self.assertEqual(state.format_time(3725), "1:02:05")
        self.assertEqual(state.format_time(-3), "0:00")

    def test_dominant_colour_favours_vivid_pixels(self):
        # Nine grey pixels and one red one: the red should win.
        pixels = bytes([128, 128, 128] * 9 + [230, 20, 20])
        r, g, b = state.dominant_colour(pixels, 10, 1, 30, 3)
        self.assertGreater(r, g + 40)
        self.assertGreater(r, b + 40)

    def test_dominant_colour_with_alpha_and_padding(self):
        pixels = bytes([0, 0, 255, 255, 9, 9]) * 2  # one blue RGBA pixel per padded row
        self.assertEqual(state.dominant_colour(pixels, 1, 2, 6, 4), (0, 0, 255))


class MotionTests(unittest.TestCase):
    def test_easings_start_and_end(self):
        for ease in (motion.linear, motion.quad_out, motion.sine_in_out, motion.back_out(0.5),
                     motion.elastic_out(2, 6)):
            self.assertAlmostEqual(ease(0), 0, places=6)
            self.assertAlmostEqual(ease(1), 1, places=6)

    def test_anim_numbers_and_tuples(self):
        a = motion.Anim(0.0)
        a.to(10.0, 1000, now=5.0)
        self.assertTrue(a.busy(5.5))
        self.assertAlmostEqual(a.get(5.5), 5.0)
        self.assertEqual(a.get(7.0), 10.0)
        self.assertFalse(a.busy(7.0))
        c = motion.Anim((0, 0, 0))
        c.to((100, 50, 0), 200, now=0.0)
        self.assertEqual(c.get(0.1), (50.0, 25.0, 0.0))

    def test_spring_settles_on_target(self):
        s = motion.Spring(340, 27)
        s.target = 1.0
        for _ in range(200):
            s.step(1 / 60.0)
        self.assertTrue(s.settled())
        self.assertAlmostEqual(s.value, 1.0, places=2)

    def test_equaliser_bar_range(self):
        values = [motion.equaliser_bar(t / 100.0, 0.42, 0.9) for t in range(200)]
        self.assertAlmostEqual(min(values), 0.2, places=2)
        self.assertAlmostEqual(max(values), 0.9, places=2)


PACTL = """Sink Input #42
\tDriver: PipeWire
\tOwner Module: n/a
\tClient: 41
\tSink: 50
\tCorked: no
\tMute: no
\tVolume: front-left: 42598 /  65% / -11.23 dB,   front-right: 42598 /  65% / -11.23 dB
\t        balance 0.00
\tProperties:
\t\tapplication.name = "spotify"
\t\tapplication.process.id = "1200"
\t\tapplication.process.binary = "spotify"
\t\tmedia.name = "Spotify"

Sink Input #57
\tDriver: PipeWire
\tMute: yes
\tVolume: mono: 65536 / 100% / 0.00 dB
\tProperties:
\t\tapplication.name = "Google Chrome"
\t\tapplication.process.id = "3402"
\t\tapplication.process.binary = "chrome"
"""


class VolumeTests(unittest.TestCase):
    def test_parse(self):
        inputs = volume.parse_sink_inputs(PACTL)
        self.assertEqual([s["id"] for s in inputs], [42, 57])
        self.assertAlmostEqual(inputs[0]["level"], 0.65)
        self.assertFalse(inputs[0]["muted"])
        self.assertTrue(inputs[1]["muted"])
        self.assertEqual(inputs[0]["props"]["application.process.binary"], "spotify")
        self.assertEqual(inputs[1]["props"]["application.name"], "Google Chrome")

    def test_match_by_child_process(self):
        # Chrome plays sound from a child of the process that owns its MPRIS name.
        parents = {3402: 3300, 3300: 1}
        inputs = volume.parse_sink_inputs(PACTL)
        ids = volume.match_inputs(inputs, 3300, ["chromium", "Google Chrome"], parents.get)
        self.assertEqual(ids, [57])

    def test_match_by_name_when_pid_unknown(self):
        inputs = volume.parse_sink_inputs(PACTL)
        self.assertEqual(volume.match_inputs(inputs, None, ["spotify", "Spotify"], lambda p: None), [42])
        self.assertEqual(volume.match_inputs(inputs, None, ["vlc", "VLC media player"], lambda p: None), [])

    def test_flatpak_spotify_by_name(self):
        # Through Flatpak the D-Bus process ID belongs to a proxy, not Spotify.
        inputs = volume.parse_sink_inputs(PACTL)
        self.assertEqual(volume.match_inputs(inputs, 999, ["spotify", "Spotify", "com.spotify.Client"],
                                             lambda p: None), [42])


class SettingsTests(unittest.TestCase):
    def test_overrides_and_problems(self):
        saved = dict(vars(settings.Settings))
        try:
            with tempfile.TemporaryDirectory() as d:
                path = os.path.join(d, "settings.ini")
                with open(path, "w", encoding="utf-8") as f:
                    f.write("[capsule]\npreferredapp = vlc\nTopOffset = 40\nFollowOtherApps = no\n"
                            "GlassOpacity = 0.5\nNoSuchThing = 1\nCollapseDelayMs = soon\n")
                problems = settings.load(path)
            S = settings.Settings
            self.assertEqual(S.PreferredApp, "vlc")
            self.assertEqual(S.TopOffset, 40)
            self.assertIs(S.FollowOtherApps, False)
            self.assertEqual(S.GlassOpacity, 0.5)
            self.assertEqual(len(problems), 2)
        finally:
            for k, v in saved.items():
                if not k.startswith("__"):
                    setattr(settings.Settings, k, v)

    def test_missing_file_is_fine(self):
        self.assertEqual(settings.load("/no/such/settings.ini"), [])


class AutostartTests(unittest.TestCase):
    def test_quoting(self):
        self.assertEqual(autostart.quote("/usr/bin/python3"), "/usr/bin/python3")
        self.assertEqual(autostart.quote("/home/a b/x"), '"/home/a b/x"')
        self.assertEqual(autostart.quote("50%"), "50%%")
        self.assertEqual(autostart.quote('a"b'), '"a\\\\"b"')

    def test_enable_disable(self):
        old = os.environ.get("XDG_CONFIG_HOME")
        with tempfile.TemporaryDirectory() as d:
            os.environ["XDG_CONFIG_HOME"] = d
            try:
                self.assertFalse(autostart.is_enabled())
                autostart.set_enabled(True, ["/usr/bin/python3", "/opt/mc/music-capsule", "--startup"], "icon")
                self.assertTrue(autostart.is_enabled())
                with open(autostart.path(), encoding="utf-8") as f:
                    self.assertIn("Exec=/usr/bin/python3 /opt/mc/music-capsule --startup", f.read())
                with open(autostart.path(), "a", encoding="utf-8") as f:
                    f.write("Hidden=true\n")
                self.assertFalse(autostart.is_enabled())
                autostart.set_enabled(False, [], "icon")
                self.assertFalse(os.path.exists(autostart.path()))
            finally:
                if old is None:
                    del os.environ["XDG_CONFIG_HOME"]
                else:
                    os.environ["XDG_CONFIG_HOME"] = old


if __name__ == "__main__":
    unittest.main()
