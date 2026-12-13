#!/bin/bash
# Starts the real capsule against a pretend music app and checks it follows
# along. Needs a session bus and a display, so run it like the Build
# workflow does:
#   dbus-run-session -- xvfb-run -a -s "-screen 0 1920x1080x24" bash linux/tests/smoke.sh
set -euo pipefail

# Use only the X display this was started on (Xvfb's), at 100% scaling, even
# from a terminal in a desktop session: otherwise the capsule would open on
# the desktop's own Wayland display, and the positions checked below assume
# 100%.
unset WAYLAND_DISPLAY GDK_SCALE GDK_DPI_SCALE
export GDK_BACKEND=x11 XDG_SESSION_TYPE=x11

here=$(cd "$(dirname "$0")" && pwd)
capsule="$here/../music-capsule"
py=${PYTHON:-python3}  # the Python that has GTK (the system one)
work=$(mktemp -d)
export XDG_STATE_HOME="$work/state" XDG_CONFIG_HOME="$work/config"
logs="$XDG_STATE_HOME/music-capsule"
player_pid=""
capsule_pid=""

finish() {
    status=$?
    [ -n "$capsule_pid" ] && kill "$capsule_pid" 2>/dev/null || true
    [ -n "$player_pid" ] && kill "$player_pid" 2>/dev/null || true
    if [ "$status" != 0 ]; then
        echo "---- events.log"; cat "$logs/events.log" 2>/dev/null || true
        echo "---- errors.log"; cat "$logs/errors.log" 2>/dev/null || true
        echo "---- capsule output"; cat "$work/capsule.out" 2>/dev/null || true
        echo "---- player calls"; cat "$work/player.log" 2>/dev/null || true
    fi
    rm -rf "$work"
    exit "$status"
}
trap finish EXIT

fail() { echo "FAIL: $*" >&2; exit 1; }

snapshot() {
    "$py" "$capsule" --snapshot="$work/snap.png" >/dev/null
    cat "$work/snap.txt"
}

expect() {  # expect <text> <what it means>
    local i
    for i in $(seq 1 25); do
        if snapshot | grep -qF -- "$1"; then
            echo "ok: $2"
            return 0
        fi
        sleep 0.2
    done
    snapshot
    fail "$2 (expected \"$1\")"
}

"$py" "$here/fake_player.py" "$work/player.log" &
player_pid=$!
sleep 1

"$py" "$capsule" --version
if "$py" "$capsule" --peek 2>/dev/null; then fail "--peek should fail while nothing runs"; fi

"$py" "$capsule" >"$work/capsule.out" 2>&1 &
capsule_pid=$!
for i in $(seq 1 50); do
    "$py" "$capsule" --peek >/dev/null 2>&1 && break
    kill -0 "$capsule_pid" 2>/dev/null || fail "the capsule stopped straight away"
    sleep 0.2
done
echo "ok: the capsule is running"

[ "$("$py" "$capsule")" = "Music Capsule is already running." ] || fail "a second copy should just say it's running"

expect "title=Test Song app=fakeplayer (Fake Player) playing=True" "follows the pretend player"
# 1920 wide, so the 452-pixel window's left edge is at 960 - 226; the glass
# sits 8 pixels below the top, 14 into the window.
expect "window=734,-6" "starts at the top centre"
expect "visible=True" "is showing"
# An empty picture this size is about 3 KB; the capsule makes it much bigger.
[ "$(stat -c %s "$work/snap.png")" -gt 8000 ] || fail "the snapshot looks empty"

gdbus call --session --dest org.mpris.MediaPlayer2.fakeplayer --object-path /org/mpris/MediaPlayer2 \
    --method org.mpris.MediaPlayer2.Player.Next >/dev/null
expect "title=Second Song" "notices the next song"

gdbus call --session --dest org.mpris.MediaPlayer2.fakeplayer --object-path /org/mpris/MediaPlayer2 \
    --method org.mpris.MediaPlayer2.Player.PlayPause >/dev/null
expect "playing=False" "notices pausing"

"$py" "$capsule" --demo
expect "title=Glass Horizon" "shows the demo song"
"$py" "$capsule" --demo-end
expect "title=Second Song" "goes back to the real song after the demo"

"$py" "$capsule" --toggle
expect "visible=False" "hides with --toggle"
"$py" "$capsule" --toggle
expect "visible=True" "shows again with --toggle"

kill "$player_pid"
player_pid=""
expect "visible=False" "hides when the music app closes"

"$py" "$capsule" --quit
for i in $(seq 1 25); do
    kill -0 "$capsule_pid" 2>/dev/null || break
    sleep 0.2
done
kill -0 "$capsule_pid" 2>/dev/null && fail "--quit didn't close it"
capsule_pid=""
echo "ok: --quit closes it"

grep -q "started v" "$logs/events.log" || fail "events.log has no start"
grep -q "asked to quit by the music-capsule command" "$logs/events.log" || fail "events.log has no quit"
if [ -s "$logs/errors.log" ]; then
    fail "errors.log isn't empty"
fi
echo "All smoke tests passed."
