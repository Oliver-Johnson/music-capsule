"""The playing app's own volume, as a stream in the sound server's mixer.

Uses pactl, which talks to PulseAudio and to PipeWire's PulseAudio service
alike, so it works on almost every desktop. Commands run on a worker thread
so a slow sound server never stalls the capsule."""

import os
import queue
import re
import shutil
import subprocess
import threading

from . import log

_HEADER = re.compile(r"^Sink Input #(\d+)\s*$")
_PROPERTY = re.compile(r'^\s*([\w.\-]+)\s*=\s*"(.*)"\s*$')
_PERCENT = re.compile(r"(\d+)%")


def parse_sink_inputs(text):
    """Reads `LC_ALL=C pactl list sink-inputs` into a list of dicts with id,
    level (0-1+), muted and props."""
    inputs = []
    current = None
    in_props = False
    for line in text.splitlines():
        m = _HEADER.match(line)
        if m:
            current = {"id": int(m.group(1)), "level": None, "muted": False, "props": {}}
            inputs.append(current)
            in_props = False
            continue
        if current is None:
            continue
        stripped = line.strip()
        if in_props:
            p = _PROPERTY.match(line)
            if p:
                current["props"][p.group(1)] = p.group(2)
                continue
            if stripped and not line.startswith("\t\t") and not line.startswith("        "):
                in_props = False
        if stripped.startswith("Mute:"):
            current["muted"] = stripped.split(":", 1)[1].strip() == "yes"
        elif stripped.startswith("Volume:"):
            levels = [int(x) for x in _PERCENT.findall(stripped)]
            if levels:
                current["level"] = sum(levels) / len(levels) / 100.0
        elif stripped == "Properties:":
            in_props = True
    return inputs


def _simplify(name):
    return re.sub(r"[^a-z0-9]", "", (name or "").lower())


def parent_pid(pid):
    """The parent of a process, from /proc, or None."""
    try:
        with open("/proc/%d/stat" % pid, encoding="utf-8", errors="replace") as f:
            stat = f.read()
        # The process name is in brackets and can contain spaces, so count
        # fields from the last bracket.
        fields = stat[stat.rindex(")") + 2:].split()
        ppid = int(fields[1])
        return ppid if ppid > 1 else None
    except (OSError, ValueError, IndexError):
        return None


def _related(a, b, parent_of, depth=8):
    """True if process a is b, or one is an ancestor of the other."""
    if a is None or b is None:
        return False
    for start, other in ((a, b), (b, a)):
        p = start
        for _ in range(depth):
            if p is None:
                break
            if p == other:
                return True
            p = parent_of(p)
    return False


def match_inputs(inputs, pid, names, parent_of=parent_pid):
    """The ids of the streams that belong to the player. Streams from the
    player's process or its children win (browsers play sound from a child
    process); failing that, streams whose app name matches the player's."""
    by_pid = []
    for s in inputs:
        try:
            spid = int(s["props"].get("application.process.id", ""))
        except ValueError:
            spid = None
        if pid and spid and _related(spid, pid, parent_of):
            by_pid.append(s["id"])
    if by_pid:
        return by_pid

    wanted = [n for n in (_simplify(x) for x in names) if len(n) >= 3]
    by_name = []
    for s in inputs:
        p = s["props"]
        keys = [_simplify(p.get(k)) for k in ("application.name", "application.process.binary",
                                               "application.id", "pipewire.access.portal.app_id",
                                               "application.icon_name")]
        keys = [k for k in keys if len(k) >= 3]
        if any(k == w or (len(w) >= 4 and w in k) or (len(k) >= 4 and k in w) for k in keys for w in wanted):
            by_name.append(s["id"])
    return by_name


class Target:
    """Which app's volume to work on: its process id (may be None) and the
    names it goes by."""

    def __init__(self, pid, names):
        self.pid = pid
        self.names = [n for n in names if n]

    def __eq__(self, other):
        return isinstance(other, Target) and self.pid == other.pid and self.names == other.names

    def __ne__(self, other):
        return not self == other


class AppVolume:
    """Reads and sets a player's volume on a worker thread. post(fn) must run
    fn on the main thread (GLib.idle_add)."""

    def __init__(self, post):
        self._post = post
        self._jobs = queue.Queue()
        self._pactl = shutil.which("pactl")
        self._warned = False
        if self._pactl is None:
            log.note("pactl wasn't found, so the volume slider is off (install pulseaudio-utils)")
        t = threading.Thread(target=self._run, name="volume", daemon=True)
        t.start()

    @property
    def available(self):
        return self._pactl is not None

    def refresh(self, target, done):
        """Calls done((level, muted)) on the main thread, or done(None) if
        the app has no stream of its own right now."""
        self._jobs.put(("refresh", target, done))

    def set_level(self, target, level):
        self._jobs.put(("level", target, level))

    def set_mute(self, target, muted, done=None):
        self._jobs.put(("mute", target, muted))
        if done is not None:
            self.refresh(target, done)

    # ---- worker thread ---------------------------------------------------

    def _run(self):
        while True:
            job = self._jobs.get()
            # Only the newest volume change matters; skip any that queued up
            # behind it while the slider was being dragged.
            while job[0] == "level":
                try:
                    nxt = self._jobs.get_nowait()
                except queue.Empty:
                    break
                if nxt[0] != "level":
                    self._jobs.put(nxt)
                    break
                job = nxt
            try:
                self._do(job)
            except Exception as e:
                log.error(e, "volume " + job[0])

    def _pactl_run(self, *args):
        env = dict(os.environ, LC_ALL="C")
        r = subprocess.run([self._pactl] + list(args), stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                           env=env, timeout=4, universal_newlines=True)
        if r.returncode != 0 and not self._warned:
            self._warned = True
            log.note("pactl " + args[0] + " failed: " + r.stderr.strip()[:200])
        return r.stdout

    def _streams(self, target):
        inputs = parse_sink_inputs(self._pactl_run("list", "sink-inputs"))
        ids = match_inputs(inputs, target.pid, target.names)
        return [s for s in inputs if s["id"] in ids]

    def _do(self, job):
        kind, target, value = job
        if self._pactl is None:
            if kind == "refresh":
                self._post(lambda: value(None))
            return
        if kind == "refresh":
            streams = self._streams(target)
            if not streams:
                result = None
            else:
                levels = [s["level"] for s in streams if s["level"] is not None]
                level = min(1.0, max(levels)) if levels else 1.0
                result = (level, all(s["muted"] for s in streams))
            self._post(lambda: value(result))
        elif kind == "level":
            pct = "%d%%" % round(max(0.0, min(1.0, value)) * 100)
            for s in self._streams(target):
                self._pactl_run("set-sink-input-volume", str(s["id"]), pct)
                if s["muted"]:
                    self._pactl_run("set-sink-input-mute", str(s["id"]), "0")
        elif kind == "mute":
            for s in self._streams(target):
                self._pactl_run("set-sink-input-mute", str(s["id"]), "1" if value else "0")
