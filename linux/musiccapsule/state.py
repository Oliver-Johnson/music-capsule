"""What's playing, and the rules for choosing which app to follow.

Nothing here talks to D-Bus or GTK, so it can be tested anywhere.
"""

import time


class MediaState:
    """What's playing right now. Read and written on the main thread only."""

    def __init__(self):
        self.has_session = False
        self.app_id = ""        # the end of the MPRIS name, such as "spotify"
        self.app_name = ""      # the name the app gives itself, such as "Spotify"
        self.title = ""
        self.artist = ""
        self.album = ""
        self.art = None         # encoded image (PNG / JPEG), or None
        self.art_version = 0    # bumps whenever art changes
        self.is_playing = False
        self.can_play_pause = False
        self.can_next = False
        self.can_previous = False
        self.can_seek = False
        self.can_shuffle = False
        self.can_repeat = False
        self.can_raise = False
        self.shuffle = False
        self.repeat = 0         # 0 off, 1 this track, 2 whole list
        self.position = 0.0     # seconds, as last reported
        self.duration = 0.0     # seconds, 0 if unknown
        self.position_at = 0.0  # time.monotonic() when position was reported

    def clear(self):
        """Back to nothing playing. Art still counts as changed."""
        version = self.art_version
        self.__init__()
        self.art_version = version + 1

    def current_position(self, now=None):
        """Apps only report the position now and then, so work out where
        playback has got to since."""
        if now is None:
            now = time.monotonic()
        p = self.position
        if self.is_playing:
            p += now - self.position_at
        if p < 0:
            p = 0.0
        if self.duration > 0 and p > self.duration:
            p = self.duration
        return p

    def rebase(self, now=None):
        """Freeze the worked-out position, so pausing doesn't make it jump."""
        if now is None:
            now = time.monotonic()
        self.position = self.current_position(now)
        self.position_at = now

    @property
    def is_spotify(self):
        return "spotify" in (self.app_id + " " + self.app_name).lower()


class Expectation:
    """After a button press the capsule shows the result straight away. Apps
    take a moment to report the change, so for a short while any report
    that still shows the old state is ignored."""

    def __init__(self):
        self.value = None
        self.until = 0.0

    def expect(self, value, seconds=2.5, now=None):
        if now is None:
            now = time.monotonic()
        self.value = value
        self.until = now + seconds

    def clear(self):
        self.until = 0.0

    def filter(self, reported, shown, now=None):
        """Returns what to show, given what the app reported."""
        if now is None:
            now = time.monotonic()
        if now < self.until and reported != self.value:
            return shown
        self.until = 0.0
        return reported


def matches(names, wanted):
    """True if wanted (case ignored) is part of any of the names."""
    wanted = (wanted or "").strip().lower()
    if not wanted:
        return False
    return any(wanted in (n or "").lower() for n in names)


def choose_player(players, preferred, follow_others):
    """Picks the player to follow. Each player needs .names (strings to match
    against the preferred app), .playing and .last_active (when it last
    started playing or appeared).

    Priority: the preferred app playing, then any other app playing (the one
    that started most recently), then the preferred app paused, then (if
    following other apps) whichever app was active most recently."""
    preferred_list = [p for p in players if matches(p.names, preferred)]
    others = [p for p in players if p not in preferred_list]

    def latest(items):
        return max(items, key=lambda p: p.last_active) if items else None

    pref_playing = latest([p for p in preferred_list if p.playing])
    if pref_playing is not None:
        return pref_playing
    if follow_others:
        other_playing = latest([p for p in others if p.playing])
        if other_playing is not None:
            return other_playing
    if preferred_list:
        return latest(preferred_list)
    if follow_others:
        return latest(players)
    return None


def next_repeat(repeat):
    """Off -> whole list -> this track -> off, the same order Spotify uses."""
    return 2 if repeat == 0 else (1 if repeat == 2 else 0)


LOOP_TO_REPEAT = {"None": 0, "Track": 1, "Playlist": 2}
REPEAT_TO_LOOP = {0: "None", 1: "Track", 2: "Playlist"}


def format_time(seconds):
    if seconds < 0:
        seconds = 0
    total = int(seconds)
    h, rest = divmod(total, 3600)
    m, s = divmod(rest, 60)
    if h:
        return "%d:%02d:%02d" % (h, m, s)
    return "%d:%02d" % (m, s)


def dominant_colour(pixels, width, height, rowstride, channels):
    """The colour the glass is tinted with: an average that favours vivid
    pixels, so a mostly grey cover with a red logo comes out red. pixels is
    RGB or RGBA bytes, as GdkPixbuf gives them."""
    r = g = b = total = 0.0
    for y in range(height):
        row = y * rowstride
        for x in range(width):
            i = row + x * channels
            R, G, B = pixels[i], pixels[i + 1], pixels[i + 2]
            hi = max(R, G, B)
            lo = min(R, G, B)
            sat = 0.0 if hi <= 0 else (hi - lo) / hi
            weight = 0.03 + sat * sat * (hi / 255.0)
            r += R * weight
            g += G * weight
            b += B * weight
            total += weight
    if total <= 0:
        return (120, 120, 140)
    return (int(r / total), int(g / total), int(b / total))
