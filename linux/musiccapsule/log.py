"""A short diary and an error log in ~/.local/state/music-capsule.

events.log notes when the capsule started and stopped, and why, so if it
ever vanishes the last lines (and heartbeat.txt) show when and how.
Problems go to errors.log rather than popping up over your work.
"""

import os
import threading
import time
import traceback

from . import paths

_lock = threading.Lock()


def _folder():
    d = paths.state_dir()
    os.makedirs(d, exist_ok=True)
    return d


def _stamp():
    return time.strftime("%Y-%m-%d %H:%M:%S")


def _append(name, text, limit):
    try:
        with _lock:
            path = os.path.join(_folder(), name)
            try:
                if os.path.getsize(path) > limit:
                    os.remove(path)
            except OSError:
                pass
            with open(path, "a", encoding="utf-8") as f:
                f.write(text)
    except OSError:
        pass


def note(message):
    _append("events.log", _stamp() + "  " + message + "\n", 128 * 1024)


def error(exc=None, context=""):
    """Logs an exception (the one being handled, if none is given)."""
    if exc is None:
        text = traceback.format_exc()
    else:
        text = "".join(traceback.format_exception(type(exc), exc, exc.__traceback__))
    if context:
        text = context + "\n" + text
    _append("errors.log", _stamp() + "  " + text.rstrip() + "\n\n", 256 * 1024)


def install_hooks():
    """Uncaught problems go to errors.log as well as the terminal, and a
    background thread's crash leaves a trace."""
    import sys
    previous = sys.excepthook

    def hook(kind, value, tb):
        error(value)
        previous(kind, value, tb)

    sys.excepthook = hook
    if hasattr(threading, "excepthook"):
        def thread_hook(args):
            error(args.exc_value, "in thread " + (args.thread.name if args.thread else "?"))
        threading.excepthook = thread_hook


def heartbeat():
    try:
        with open(os.path.join(_folder(), "heartbeat.txt"), "w", encoding="utf-8") as f:
            f.write("Last seen running: " + _stamp())
    except OSError:
        pass
