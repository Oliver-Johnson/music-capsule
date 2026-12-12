"""Easing curves, timed animations and the springs behind the capsule's
motion. The curves match the WPF ones the Windows version uses, so both
move the same way. Nothing here needs GTK."""

import math


def linear(t):
    return t


def quad_out(t):
    return 1 - (1 - t) * (1 - t)


def sine_in_out(t):
    return (1 - math.cos(math.pi * t)) / 2


def back_out(amplitude):
    def ease_in(t):
        return t * t * t - t * amplitude * math.sin(math.pi * t)
    return lambda t: 1 - ease_in(1 - t)


def elastic_out(oscillations, springiness):
    def ease_in(t):
        expo = (math.exp(springiness * t) - 1) / (math.exp(springiness) - 1)
        return expo * math.sin((math.pi * 2 * oscillations + math.pi / 2) * t)
    return lambda t: 1 - ease_in(1 - t)


def lerp(a, b, t):
    return a + (b - a) * t


def clamp01(v):
    return 0.0 if v < 0 else (1.0 if v > 1 else v)


class Anim:
    """A value (a number or a tuple of numbers) that eases to a new value over
    a set time. Times are in seconds, from time.monotonic()."""

    def __init__(self, value):
        self.start = value
        self.end = value
        self.t0 = 0.0
        self.duration = 0.0
        self.ease = linear

    def to(self, end, ms, now, ease=linear, start=None):
        self.start = self.get(now) if start is None else start
        self.end = end
        self.t0 = now
        self.duration = ms / 1000.0
        self.ease = ease

    def set(self, value):
        self.start = self.end = value
        self.duration = 0.0

    def busy(self, now):
        return self.duration > 0 and now < self.t0 + self.duration

    def get(self, now):
        if self.duration <= 0 or now >= self.t0 + self.duration:
            return self.end
        t = self.ease(max(0.0, (now - self.t0) / self.duration))
        if isinstance(self.end, tuple):
            return tuple(a + (b - a) * t for a, b in zip(self.start, self.end))
        return self.start + (self.end - self.start) * t


class Spring:
    """A damped spring towards a target, stepped a few times per frame so it
    stays stable when frames are late."""

    def __init__(self, stiffness, damping, value=0.0):
        self.k = stiffness
        self.c = damping
        self.value = value
        self.velocity = 0.0
        self.target = value

    def step(self, dt, steps=4):
        h = dt / steps
        for _ in range(steps):
            a = self.k * (self.target - self.value) - self.c * self.velocity
            self.velocity += a * h
            self.value += self.velocity * h

    def settled(self, pos_eps=0.0015, vel_eps=0.003):
        return abs(self.target - self.value) < pos_eps and abs(self.velocity) < vel_eps

    def snap(self, value=None):
        self.value = self.target if value is None else value
        self.velocity = 0.0
        if value is not None:
            self.target = value


def equaliser_bar(seconds, period, peak, low=0.2):
    """Height (0-1) of an equaliser bar that bounces between low and peak,
    rising for one period and falling for the next."""
    phase = (seconds % (2 * period)) / period
    t = phase if phase < 1 else 2 - phase
    return low + (peak - low) * sine_in_out(t)
