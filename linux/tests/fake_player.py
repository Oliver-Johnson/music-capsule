"""A pretend music app for the smoke test: it owns
org.mpris.MediaPlayer2.fakeplayer on the session bus and answers like a
real MPRIS player, so the capsule can be tested without one."""

import os
import sys
import time

from gi.repository import Gio, GLib

NAME = "org.mpris.MediaPlayer2.fakeplayer"
PATH = "/org/mpris/MediaPlayer2"
ROOT = "org.mpris.MediaPlayer2"
PLAYER = "org.mpris.MediaPlayer2.Player"

XML = """
<node>
  <interface name="org.mpris.MediaPlayer2">
    <method name="Raise"/>
    <method name="Quit"/>
    <property name="Identity" type="s" access="read"/>
    <property name="DesktopEntry" type="s" access="read"/>
    <property name="CanRaise" type="b" access="read"/>
    <property name="CanQuit" type="b" access="read"/>
    <property name="HasTrackList" type="b" access="read"/>
    <property name="SupportedUriSchemes" type="as" access="read"/>
    <property name="SupportedMimeTypes" type="as" access="read"/>
  </interface>
  <interface name="org.mpris.MediaPlayer2.Player">
    <method name="PlayPause"/>
    <method name="Play"/>
    <method name="Pause"/>
    <method name="Stop"/>
    <method name="Next"/>
    <method name="Previous"/>
    <method name="Seek"><arg name="Offset" type="x" direction="in"/></method>
    <method name="SetPosition">
      <arg name="TrackId" type="o" direction="in"/>
      <arg name="Position" type="x" direction="in"/>
    </method>
    <signal name="Seeked"><arg name="Position" type="x"/></signal>
    <property name="PlaybackStatus" type="s" access="read"/>
    <property name="LoopStatus" type="s" access="readwrite"/>
    <property name="Shuffle" type="b" access="readwrite"/>
    <property name="Metadata" type="a{sv}" access="read"/>
    <property name="Position" type="x" access="read"/>
    <property name="Volume" type="d" access="readwrite"/>
    <property name="Rate" type="d" access="readwrite"/>
    <property name="MinimumRate" type="d" access="read"/>
    <property name="MaximumRate" type="d" access="read"/>
    <property name="CanGoNext" type="b" access="read"/>
    <property name="CanGoPrevious" type="b" access="read"/>
    <property name="CanPlay" type="b" access="read"/>
    <property name="CanPause" type="b" access="read"/>
    <property name="CanSeek" type="b" access="read"/>
    <property name="CanControl" type="b" access="read"/>
  </interface>
</node>
"""

SONGS = [("Test Song", "Test Artist", "Test Album"), ("Second Song", "Other Artist", "Other Album")]
ART = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "docs", "images", "collapsed-dark.png")


class Player:
    def __init__(self, log_path):
        self.log_path = log_path
        self.bus = None
        self.song = 0
        self.playing = True
        self.shuffle = False
        self.loop = "None"
        self.position = 30.0
        self.position_at = time.monotonic()

    def note(self, text):
        if self.log_path:
            with open(self.log_path, "a", encoding="utf-8") as f:
                f.write(text + "\n")

    def now(self):
        p = self.position
        if self.playing:
            p += time.monotonic() - self.position_at
        return int(p * 1e6)

    def metadata(self):
        title, artist, album = SONGS[self.song]
        return {
            "mpris:trackid": GLib.Variant("o", "/org/mpris/MediaPlayer2/Track/%d" % self.song),
            "mpris:length": GLib.Variant("x", 200 * 1000000),
            "mpris:artUrl": GLib.Variant("s", Gio.File.new_for_path(os.path.abspath(ART)).get_uri()),
            "xesam:title": GLib.Variant("s", title),
            "xesam:artist": GLib.Variant("as", [artist]),
            "xesam:album": GLib.Variant("s", album),
        }

    def props(self, iface):
        if iface == ROOT:
            return {
                "Identity": GLib.Variant("s", "Fake Player"),
                "DesktopEntry": GLib.Variant("s", "fakeplayer"),
                "CanRaise": GLib.Variant("b", True),
                "CanQuit": GLib.Variant("b", False),
                "HasTrackList": GLib.Variant("b", False),
                "SupportedUriSchemes": GLib.Variant("as", []),
                "SupportedMimeTypes": GLib.Variant("as", []),
            }
        return {
            "PlaybackStatus": GLib.Variant("s", "Playing" if self.playing else "Paused"),
            "LoopStatus": GLib.Variant("s", self.loop),
            "Shuffle": GLib.Variant("b", self.shuffle),
            "Metadata": GLib.Variant("a{sv}", self.metadata()),
            "Position": GLib.Variant("x", self.now()),
            "Volume": GLib.Variant("d", 1.0),
            "Rate": GLib.Variant("d", 1.0),
            "MinimumRate": GLib.Variant("d", 1.0),
            "MaximumRate": GLib.Variant("d", 1.0),
            "CanGoNext": GLib.Variant("b", True),
            "CanGoPrevious": GLib.Variant("b", True),
            "CanPlay": GLib.Variant("b", True),
            "CanPause": GLib.Variant("b", True),
            "CanSeek": GLib.Variant("b", True),
            "CanControl": GLib.Variant("b", True),
        }

    def changed(self, *names):
        all_props = self.props(PLAYER)
        self.bus.emit_signal(None, PATH, "org.freedesktop.DBus.Properties", "PropertiesChanged",
                             GLib.Variant("(sa{sv}as)", (PLAYER, {n: all_props[n] for n in names}, [])))

    def set_position(self, seconds):
        self.position = max(0.0, seconds)
        self.position_at = time.monotonic()
        self.bus.emit_signal(None, PATH, PLAYER, "Seeked", GLib.Variant("(x)", (self.now(),)))

    def call(self, bus, sender, path, iface, method, params, invocation):
        self.note(iface + "." + method + " " + str(params.unpack()))
        if iface == "org.freedesktop.DBus.Properties":
            args = params.unpack()
            if method == "Get":
                invocation.return_value(GLib.Variant("(v)", (self.props(args[0])[args[1]],)))
            elif method == "GetAll":
                invocation.return_value(GLib.Variant("(a{sv})", (self.props(args[0]),)))
            elif method == "Set":
                _iface, name, value = args
                if name == "Shuffle":
                    self.shuffle = bool(value)
                elif name == "LoopStatus":
                    self.loop = str(value)
                invocation.return_value(None)
                self.changed(name)
            return
        if method in ("PlayPause", "Play", "Pause", "Stop"):
            self.position = self.now() / 1e6
            self.position_at = time.monotonic()
            self.playing = {"PlayPause": not self.playing, "Play": True}.get(method, False)
            invocation.return_value(None)
            self.changed("PlaybackStatus")
        elif method in ("Next", "Previous"):
            self.song = (self.song + 1) % len(SONGS) if method == "Next" else max(0, self.song - 1)
            self.position = 0.0
            self.position_at = time.monotonic()
            invocation.return_value(None)
            self.changed("Metadata", "PlaybackStatus")
        elif method == "SetPosition":
            invocation.return_value(None)
            self.set_position(params.unpack()[1] / 1e6)
        elif method == "Seek":
            invocation.return_value(None)
            self.set_position(self.now() / 1e6 + params.unpack()[0] / 1e6)
        else:
            invocation.return_value(None)

    def acquired(self, bus, name):
        self.bus = bus
        node = Gio.DBusNodeInfo.new_for_xml(XML)
        for info in node.interfaces:
            bus.register_object(PATH, info, self.call, None, None)


def main():
    player = Player(sys.argv[1] if len(sys.argv) > 1 else None)
    Gio.bus_own_name(Gio.BusType.SESSION, NAME, Gio.BusNameOwnerFlags.NONE,
                     player.acquired, lambda *a: print("fake player ready", flush=True),
                     lambda *a: sys.exit("couldn't own " + NAME))
    GLib.MainLoop().run()


if __name__ == "__main__":
    main()
