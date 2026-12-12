"""Track info and playback commands through MPRIS, the D-Bus interface Linux
music apps and browsers offer for media keys and desktop media widgets.
It plays the part Windows' media controls play in the Windows version."""

import base64
import threading
import time
import urllib.parse
import urllib.request

from gi.repository import Gio, GLib

from . import log
from .settings import Settings
from .state import (LOOP_TO_REPEAT, REPEAT_TO_LOOP, Expectation, MediaState, choose_player,
                    next_repeat)
from .volume import Target

PREFIX = "org.mpris.MediaPlayer2."
PATH = "/org/mpris/MediaPlayer2"
ROOT = "org.mpris.MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"
PROPS = "org.freedesktop.DBus.Properties"
NO_TRACK = "/org/mpris/MediaPlayer2/TrackList/NoTrack"

# Helpers that mirror another app's player rather than being one.
MIRRORS = ("playerctld",)

MAX_ART = 16 * 1024 * 1024


class Player:
    def __init__(self, bus_name, owner):
        self.bus_name = bus_name
        self.owner = owner
        self.short = bus_name[len(PREFIX):]
        self.identity = ""
        self.desktop_entry = ""
        self.can_raise = False
        self.props = {}
        self.pid = None
        self.position = 0.0
        self.position_at = 0.0
        self.last_active = time.monotonic()
        self.subscriptions = []
        self.ready = False

    @property
    def playing(self):
        return self.props.get("PlaybackStatus") == "Playing"

    @property
    def names(self):
        # "chromium.instance1234" -> "chromium" as well as the whole thing.
        return [self.short.split(".")[0], self.short, self.identity, self.desktop_entry]

    @property
    def metadata(self):
        md = self.props.get("Metadata")
        return md if isinstance(md, dict) else {}


def _text(value):
    if isinstance(value, (list, tuple)):
        return ", ".join(str(v) for v in value if v)
    return str(value) if value else ""


def _micros(value):
    try:
        return max(0, int(value))
    except (TypeError, ValueError):
        return 0


class MediaController:
    def __init__(self):
        self.state = MediaState()
        self.on_changed = []        # anything changed (often; cheap to handle)
        self.on_track_changed = []  # a different song started (not the first one seen)
        self.players = {}
        self.current = None
        self.bus = None
        self.demo = False
        self._demo_timer = 0
        self._poll_id = 0
        self._polls = 0
        self._expect_playing = Expectation()
        self._expect_shuffle = Expectation()
        self._expect_repeat = Expectation()
        self._hold_timeline_until = 0.0
        self._had_track = False
        self._art_url = None
        self._art_request = 0
        self._art_cache = {}
        self._art_hash = None

    # ---- starting and stopping -------------------------------------------

    def start(self):
        try:
            self.bus = Gio.bus_get_sync(Gio.BusType.SESSION, None)
        except GLib.Error as e:
            log.error(e, "couldn't connect to the session bus")
            return
        self.bus.signal_subscribe("org.freedesktop.DBus", "org.freedesktop.DBus", "NameOwnerChanged",
                                  "/org/freedesktop/DBus", "org.mpris.MediaPlayer2",
                                  Gio.DBusSignalFlags.MATCH_ARG0_NAMESPACE, self._on_name_owner_changed)
        self._call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus", "ListNames",
                   None, self._on_names)
        self._poll_id = GLib.timeout_add(1000, self._poll)

    def stop(self):
        if self._poll_id:
            GLib.source_remove(self._poll_id)
            self._poll_id = 0
        for name in list(self.players):
            self._remove(name)

    # ---- D-Bus plumbing ----------------------------------------------------

    def _call(self, dest, path, iface, method, params, done=None, quiet=False):
        if self.bus is None:
            return

        def finish(bus, result):
            try:
                value = bus.call_finish(result)
            except GLib.Error as e:
                if not quiet:
                    log.error(e, "D-Bus " + method + " on " + dest)
                return
            if done is not None:
                try:
                    done(value.unpack() if value is not None else ())
                except Exception as e:
                    log.error(e, "handling " + method)

        self.bus.call(dest, path, iface, method, params, None, Gio.DBusCallFlags.NONE, 4000, None, finish)

    def _player_call(self, method, params=None):
        p = self.current
        if p is None or self.demo:
            return
        self._call(p.owner, PATH, PLAYER, method, params, lambda r: self._refresh(p))

    def _set_property(self, name, variant):
        p = self.current
        if p is None or self.demo:
            return
        self._call(p.owner, PATH, PROPS, "Set", GLib.Variant("(ssv)", (PLAYER, name, variant)),
                   lambda r: self._refresh(p))

    # ---- finding players ---------------------------------------------------

    def _on_names(self, result):
        for name in result[0]:
            if name.startswith(PREFIX):
                self._call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                           "GetNameOwner", GLib.Variant("(s)", (name,)),
                           lambda r, n=name: self._add(n, r[0]), quiet=True)

    def _on_name_owner_changed(self, bus, sender, path, iface, signal, params):
        name, old, new = params.unpack()
        if not name.startswith(PREFIX):
            return
        if old:
            self._remove(name)
        if new:
            self._add(name, new)

    def _add(self, name, owner):
        if name in self.players or name[len(PREFIX):].split(".")[0] in MIRRORS:
            return
        p = Player(name, owner)
        self.players[name] = p
        p.subscriptions.append(self.bus.signal_subscribe(
            owner, PROPS, "PropertiesChanged", PATH, None, Gio.DBusSignalFlags.NONE,
            lambda *a: self._on_properties(p, a[5])))
        p.subscriptions.append(self.bus.signal_subscribe(
            owner, PLAYER, "Seeked", PATH, None, Gio.DBusSignalFlags.NONE,
            lambda *a: self._on_seeked(p, a[5])))
        self._call(owner, PATH, PROPS, "GetAll", GLib.Variant("(s)", (ROOT,)),
                   lambda r: self._on_root(p, r[0]), quiet=True)
        self._call("org.freedesktop.DBus", "/org/freedesktop/DBus", "org.freedesktop.DBus",
                   "GetConnectionUnixProcessID", GLib.Variant("(s)", (owner,)),
                   lambda r: setattr(p, "pid", r[0]), quiet=True)
        self._refresh(p)

    def _remove(self, name):
        p = self.players.pop(name, None)
        if p is None:
            return
        for sub in p.subscriptions:
            self.bus.signal_unsubscribe(sub)
        p.subscriptions = []
        # _pick() sees the player has gone and moves on (or shows nothing).
        self._pick()

    # ---- reading players ---------------------------------------------------

    def _refresh(self, p):
        """Re-reads everything about a player."""
        if p.bus_name not in self.players:
            return
        self._call(p.owner, PATH, PROPS, "GetAll", GLib.Variant("(s)", (PLAYER,)),
                   lambda r: self._on_all(p, r[0]), quiet=True)

    def _on_root(self, p, props):
        p.identity = str(props.get("Identity", "") or "")
        p.desktop_entry = str(props.get("DesktopEntry", "") or "")
        p.can_raise = bool(props.get("CanRaise", False))
        if p is self.current:
            self._apply(p)

    def _on_all(self, p, props):
        was_playing = p.playing
        p.props = dict(props)
        if "Position" in props:
            self._take_position(p, props["Position"])
        if p.playing and not was_playing:
            p.last_active = time.monotonic()
        p.ready = True
        self._pick()
        if p is self.current:
            self._apply(p)

    def _on_properties(self, p, params):
        iface, changed, invalidated = params.unpack()
        if iface == ROOT:
            self._on_root(p, {"Identity": changed.get("Identity", p.identity),
                              "DesktopEntry": changed.get("DesktopEntry", p.desktop_entry),
                              "CanRaise": changed.get("CanRaise", p.can_raise)})
            return
        if iface != PLAYER:
            return
        was_playing = p.playing
        p.props.update(changed)
        if invalidated:
            self._refresh(p)
        if p.playing and not was_playing:
            p.last_active = time.monotonic()
        if "PlaybackStatus" in changed or "Metadata" in changed:
            # The position isn't announced, so ask for it.
            self._read_position(p)
        self._pick()
        if p is self.current:
            self._apply(p)

    def _on_seeked(self, p, params):
        self._take_position(p, params.unpack()[0], force=True)
        if p is self.current:
            self._apply(p)

    def _read_position(self, p):
        self._call(p.owner, PATH, PROPS, "Get", GLib.Variant("(ss)", (PLAYER, "Position")),
                   lambda r: self._on_position(p, r[0]), quiet=True)

    def _on_position(self, p, value):
        if self._take_position(p, value) and p is self.current:
            self._apply(p)

    def _take_position(self, p, micros, force=False):
        # Right after a skip or seek, ignore reports from before it, so the
        # bar doesn't jump back.
        now = time.monotonic()
        if not force and p is self.current and now < self._hold_timeline_until:
            return False
        p.position = _micros(micros) / 1e6
        p.position_at = now
        return True

    def _poll(self):
        if self.demo:
            self._raise()
            return True
        self._polls += 1
        if self._polls % 3 == 0:
            # A player that wasn't ready to answer when it appeared.
            for other in self.players.values():
                if not other.ready:
                    self._refresh(other)
        p = self.current
        if p is not None:
            if p.playing or self._polls % 5 == 0:
                self._read_position(p)
            # Some apps don't announce every change, so look again now and then.
            if self._polls % 5 == 0:
                self._refresh(p)
        return True

    # ---- choosing which app to follow --------------------------------------

    def _pick(self):
        if self.demo:
            return
        ready = [p for p in self.players.values() if p.ready]
        best = choose_player(ready, Settings.PreferredApp, Settings.FollowOtherApps)
        if best is self.current:
            return
        self.current = best
        if best is None:
            self.state.has_session = False
            self.state.is_playing = False
            self._raise()
            return
        self._read_position(best)
        self._apply(best)

    def _apply(self, p):
        """Copies a player's details into the state the capsule shows."""
        if self.demo or p is not self.current:
            return
        st = self.state
        now = time.monotonic()
        props = p.props
        md = p.metadata

        playing = self._expect_playing.filter(p.playing, st.is_playing, now)
        if playing != st.is_playing:
            st.rebase(now)
        st.has_session = True
        st.app_id = p.short
        st.app_name = p.identity or p.short.split(".")[0]
        st.is_playing = playing

        control = bool(props.get("CanControl", True))
        st.duration = _micros(md.get("mpris:length", 0)) / 1e6
        st.can_play_pause = control and bool(props.get("CanPlay", False) or props.get("CanPause", False))
        st.can_next = control and bool(props.get("CanGoNext", False))
        st.can_previous = control and bool(props.get("CanGoPrevious", False))
        st.can_seek = control and bool(props.get("CanSeek", False)) and st.duration > 0
        st.can_shuffle = control and "Shuffle" in props
        st.can_repeat = control and "LoopStatus" in props
        st.can_raise = p.can_raise
        st.shuffle = self._expect_shuffle.filter(bool(props.get("Shuffle", False)), st.shuffle, now)
        st.repeat = self._expect_repeat.filter(LOOP_TO_REPEAT.get(props.get("LoopStatus"), 0), st.repeat, now)

        if now >= self._hold_timeline_until and p.position_at > 0:
            st.position = p.position
            st.position_at = p.position_at

        title = _text(md.get("xesam:title"))
        artist = _text(md.get("xesam:artist")) or _text(md.get("xesam:albumArtist"))
        album = _text(md.get("xesam:album"))
        new_track = (title, artist, album) != (st.title, st.artist, st.album)
        st.title, st.artist, st.album = title, artist, album

        url = str(md.get("mpris:artUrl", "") or "")
        if url != self._art_url:
            self._art_url = url
            self._load_art(url)
        self._raise()

        if new_track and title:
            if self._had_track:
                for cb in self.on_track_changed:
                    cb()
            self._had_track = True

    def _raise(self):
        for cb in self.on_changed:
            cb()

    # ---- cover art -----------------------------------------------------------

    def _load_art(self, url):
        self._art_request += 1
        request = self._art_request

        def done(data):
            if request != self._art_request or self.demo:
                return
            if data is not None and len(self._art_cache) < 12:
                self._art_cache[url] = data
            self._set_art(data)

        if not url:
            done(None)
        elif url in self._art_cache:
            done(self._art_cache[url])
        elif url.startswith("file://"):
            def loaded(f, result):
                try:
                    ok, contents, _etag = f.load_contents_finish(result)
                    done(bytes(contents) if ok and len(contents) <= MAX_ART else None)
                except GLib.Error:
                    done(None)
            Gio.File.new_for_uri(url).load_contents_async(None, loaded)
        elif url.startswith("data:"):
            try:
                header, payload = url.split(",", 1)
                data = base64.b64decode(payload) if header.endswith(";base64") else urllib.parse.unquote_to_bytes(payload)
                done(data if len(data) <= MAX_ART else None)
            except (ValueError, TypeError):
                done(None)
        elif url.startswith("https://") and Settings.FetchCoverArt:
            def fetch():
                data = None
                try:
                    req = urllib.request.Request(url, headers={"User-Agent": "MusicCapsule"})
                    with urllib.request.urlopen(req, timeout=8) as r:
                        data = r.read(MAX_ART + 1)
                    if len(data) > MAX_ART:
                        data = None
                except Exception as e:
                    log.error(e, "downloading cover art")

                def deliver():
                    done(data)
                    return False
                GLib.idle_add(deliver)
            threading.Thread(target=fetch, name="art", daemon=True).start()
        else:
            done(None)

    def _set_art(self, data):
        h = hash(data) if data else None
        if h == self._art_hash:
            return
        self._art_hash = h
        self.state.art = data
        self.state.art_version += 1
        self._raise()

    # ---- commands ------------------------------------------------------------

    def _has_target(self):
        return self.current is not None or self.demo

    def play_pause(self):
        if not self._has_target():
            return
        st = self.state
        st.rebase()
        st.is_playing = not st.is_playing
        self._expect_playing.expect(st.is_playing)
        self._raise()
        self._player_call("PlayPause")

    def next(self):
        self._skip("Next")

    def previous(self):
        self._skip("Previous")

    def _skip(self, method):
        # Either way the new (or restarted) song begins at 0:00, so show that now.
        if not self._has_target():
            return
        now = time.monotonic()
        self.state.position = 0.0
        self.state.position_at = now
        if self.current is not None:
            self.current.position = 0.0
            self.current.position_at = now
        self._hold_timeline_until = now + 1.5
        self._raise()
        self._player_call(method)

    def seek(self, seconds):
        st = self.state
        if not self._has_target() or not st.can_seek:
            return
        now = time.monotonic()
        before = st.current_position(now)
        st.position = seconds
        st.position_at = now
        self._hold_timeline_until = now + 2
        p = self.current
        if p is not None:
            p.position = seconds
            p.position_at = now
        self._raise()
        if p is None or self.demo:
            return
        # SetPosition needs the track's ID; without one, seek by an offset.
        track = str(p.metadata.get("mpris:trackid", "") or "")
        if track and track != NO_TRACK and GLib.Variant.is_object_path(track):
            self._player_call("SetPosition", GLib.Variant("(ox)", (track, int(seconds * 1e6))))
        else:
            self._player_call("Seek", GLib.Variant("(x)", (int((seconds - before) * 1e6),)))

    def toggle_shuffle(self):
        if not self._has_target():
            return
        st = self.state
        st.shuffle = not st.shuffle
        self._expect_shuffle.expect(st.shuffle)
        self._raise()
        self._set_property("Shuffle", GLib.Variant("b", st.shuffle))

    def cycle_repeat(self):
        if not self._has_target():
            return
        st = self.state
        st.repeat = next_repeat(st.repeat)
        self._expect_repeat.expect(st.repeat)
        self._raise()
        self._set_property("LoopStatus", GLib.Variant("s", REPEAT_TO_LOOP[st.repeat]))

    def raise_app(self):
        """Brings the playing app's window forward, or opens Spotify if no
        app is open and Spotify is the preferred one."""
        if self.demo:
            return
        p = self.current
        if p is not None:
            if p.can_raise:
                self._call(p.owner, PATH, ROOT, "Raise", None)
            return
        if "spotify" not in Settings.PreferredApp.lower():
            return
        for desktop_id in ("spotify.desktop", "com.spotify.Client.desktop", "spotify_spotify.desktop"):
            try:
                info = Gio.DesktopAppInfo.new(desktop_id)
            except TypeError:
                info = None
            if info is not None:
                try:
                    info.launch([], None)
                except GLib.Error as e:
                    log.error(e, "opening Spotify")
                return

    def volume_target(self):
        p = self.current
        if p is None:
            return None
        return Target(p.pid, p.names)

    # ---- demo mode -------------------------------------------------------------
    # A made-up song with drawn cover art, for screenshots that shouldn't show
    # anyone's real music. `music-capsule --demo` turns it on and --demo-end
    # off; it switches itself off after a minute in case nothing does. While
    # it's on, the buttons only change the demo, never the real app.

    def start_demo(self):
        if self._demo_timer:
            GLib.source_remove(self._demo_timer)
        self._demo_timer = GLib.timeout_add_seconds(60, self._demo_timeout)
        if self.demo:
            return
        from .paint import demo_art
        self.demo = True
        self._art_request += 1
        st = self.state
        st.has_session = True
        st.app_id = "spotify (demo)"
        st.app_name = "Spotify"
        st.title = "Glass Horizon"
        st.artist = "Nova Lights"
        st.album = "Afterglow"
        st.art = demo_art()
        st.art_version += 1
        st.is_playing = True
        st.can_play_pause = st.can_next = st.can_previous = True
        st.can_seek = st.can_shuffle = st.can_repeat = st.can_raise = True
        st.shuffle = True
        st.repeat = 0
        st.duration = 214.0
        st.position = 82.0
        st.position_at = time.monotonic()
        self._raise()

    def _demo_timeout(self):
        self._demo_timer = 0
        self.end_demo()
        return False

    def end_demo(self):
        if self._demo_timer:
            GLib.source_remove(self._demo_timer)
            self._demo_timer = 0
        if not self.demo:
            return
        self.demo = False
        # Forget the demo completely and read the real app afresh, without
        # treating the real song as a track change.
        self.state.clear()
        self.current = None
        self._art_url = None
        self._art_hash = None
        self._had_track = False
        for e in (self._expect_playing, self._expect_shuffle, self._expect_repeat):
            e.clear()
        self._pick()
        self._raise()
