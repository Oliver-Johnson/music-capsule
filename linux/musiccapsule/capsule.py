"""The capsule window: drawing, expanding and collapsing, hover, the
controls, dragging, and placement on displays.

Everything is drawn by hand with cairo in one drawing area, and the controls
are hit-tested by hand, much as the Windows version builds its layers in
code. Sizes, springs and timings are the Windows version's, so the two look
and move alike."""

import json
import os
import time

import cairo
from gi.repository import Gdk, GLib, Gtk, Pango

from . import APP_NAME, log, paint, paths, placement as placing
from .motion import Anim, Spring, back_out, clamp01, elastic_out, equaliser_bar, lerp, quad_out
from .settings import Settings
from .state import format_time

# Sizes in pixels at 100% scaling (GTK takes care of HiDPI).
CAP_W, CAP_H, CAP_R = 300.0, 46.0, 23.0
EXP_W, EXP_H, EXP_R = 384.0, 218.0, 30.0
# Room around the glass for the shadow and the springy overshoot.
PAD_SIDE, PAD_TOP, PAD_BOTTOM = 34.0, 14.0, 44.0
WIN_W = int(EXP_W + 2 * PAD_SIDE)
WIN_H = int(PAD_TOP + EXP_H + 22 + PAD_BOTTOM)

FG = (1.0, 1.0, 1.0, 1.0)
FG2_ALPHA = 185 / 255.0
TRACK_ALPHA = 70 / 255.0
TINT_ALPHA = 110

EQ_PERIODS = (0.42, 0.57, 0.36, 0.5)
EQ_PEAKS = (0.9, 1.0, 0.75, 0.95)


def _fg(alpha):
    return (1.0, 1.0, 1.0, alpha)


class Button:
    """A round glass button that squishes when pressed and springs back."""

    def __init__(self, name, size, cx, cy, prominent=False):
        self.name = name
        self.size = size
        self.cx = cx
        self.cy = cy
        self.prominent = prominent
        self.hover = Anim(0.0)
        self.scale = Anim(1.0)
        self.pop = Anim(1.0)
        self.pop_alpha = Anim(1.0)
        self.hovered = False
        self.dimmed = False
        self.on = True
        self.visible = True

    def anims(self):
        return (self.hover, self.scale, self.pop, self.pop_alpha)

    def contains(self, x, y):
        r = self.size / 2.0
        return self.visible and (x - self.cx) ** 2 + (y - self.cy) ** 2 <= r * r

    @property
    def opacity(self):
        # Shuffle and repeat show whether they're on by being fully or half opaque.
        return 0.3 if self.dimmed else (1.0 if self.on else 0.5)


class Slider:
    """A thin glass slider. The track thickens and a knob appears on hover."""

    def __init__(self, name, x, y, w):
        self.name = name
        self.x = x
        self.y = y
        self.w = w
        self.h = 18.0
        self.value = 0.0
        self.dragging = False
        self.hovered = False
        self.enabled = True
        self.grow = Anim(0.0)

    def contains(self, x, y):
        return self.enabled and self.x - 4 <= x <= self.x + self.w + 4 and self.y <= y <= self.y + self.h

    def value_at(self, x):
        return clamp01((x - self.x) / self.w) if self.w > 0 else 0.0


class _Moved:
    """A mouse event with its position moved into the capsule's own
    coordinates, for when the capsule is drawn inside a bigger surface.
    Everything else is read from the event itself (raw)."""

    def __init__(self, event, dx, dy):
        self.raw = event
        self.x = event.x - dx
        self.y = event.y - dy

    def __getattr__(self, name):
        return getattr(self.raw, name)


class Capsule(Gtk.Window):
    def __init__(self, media, volume, placement):
        Gtk.Window.__init__(self, type=placement.window_type())
        self.media = media
        self.volume = volume
        self.placement = placement
        self.menu_requested = None  # set by the app: fn(event)

        self.set_title(APP_NAME)
        placement.setup(self)
        self.set_app_paintable(True)
        # A layer-shell surface fills the display (see placement.py).
        self.set_resizable(placement.fills_display)
        self.set_default_size(WIN_W, WIN_H)
        self.set_size_request(WIN_W, WIN_H)
        screen = self.get_screen()
        visual = screen.get_rgba_visual()
        self.composited = visual is not None and screen.is_composited()
        if visual is not None:
            self.set_visual(visual)

        self.area = Gtk.DrawingArea()
        self.area.set_has_tooltip(True)
        self.area.add_events(Gdk.EventMask.POINTER_MOTION_MASK | Gdk.EventMask.BUTTON_PRESS_MASK
                             | Gdk.EventMask.BUTTON_RELEASE_MASK | Gdk.EventMask.SCROLL_MASK
                             | Gdk.EventMask.SMOOTH_SCROLL_MASK | Gdk.EventMask.ENTER_NOTIFY_MASK
                             | Gdk.EventMask.LEAVE_NOTIFY_MASK)
        self.area.connect("draw", self._on_draw)
        self.area.connect("motion-notify-event", self._local(self._on_motion))
        self.area.connect("button-press-event", self._local(self._on_press))
        self.area.connect("button-release-event", self._local(self._on_release))
        self.area.connect("scroll-event", self._local(self._on_scroll))
        self.area.connect("enter-notify-event", self._local(self._on_enter))
        self.area.connect("leave-notify-event", self._local(self._on_leave))
        self.area.connect("query-tooltip", self._on_tooltip)
        self.add(self.area)

        settings = Gtk.Settings.get_default()
        if settings is not None and settings.props.gtk_font_name:
            paint.set_font_family(Pango.FontDescription.from_string(settings.props.gtk_font_name).get_family())

        self._anims = []
        # Two springs (width and height) so the capsule morphs rather than
        # simply scaling: it widens a little ahead of dropping down.
        self.sw = Spring(340, 27)
        self.sh = Spring(250, 25)
        self.target = 0.0
        self.lift = Spring(320, 20)
        self.stretch_x = self.stretch_y = 1.0
        self.alpha = self._anim(0.0)
        self.text_alpha = self._anim(1.0)
        self.art_alpha = self._anim(1.0)
        self.tint = self._anim(paint.PLACEHOLDER_TINT)
        self.eq = [self._anim(0.22) for _ in range(4)]
        self.eq_start = 0.0

        # Controls, in the coordinates of the small capsule (300 x 46) or the
        # expanded player (384 x 218).
        self.mini_play = Button("play", 32, CAP_W - 7 - 16, CAP_H / 2, prominent=True)
        self.play = Button("play", 50, 192, 150, prominent=True)
        self.prev = Button("previous", 42, 132, 150)
        self.next = Button("next", 42, 252, 150)
        self.shuffle = Button("shuffle", 34, 80, 150)
        self.repeat = Button("repeat", 34, 304, 150)
        self.open = Button("open", 28, 354, 30)
        self.mute = Button("volume", 24, 28, 190)
        self.mini_buttons = [self.mini_play]
        self.full_buttons = [self.play, self.prev, self.next, self.shuffle, self.repeat, self.open, self.mute]
        for b in self.mini_buttons + self.full_buttons:
            self._anims.extend(b.anims())
        self.progress = Slider("progress", 16, 92, 352)
        self.vol_slider = Slider("volume", 46, 181, 282)
        for s in (self.progress, self.vol_slider):
            self._anims.append(s.grow)

        self.title = self.artist = self.album = ""
        self.artist_override = None
        self.artist_override_until = 0.0
        self.picture = paint.Art()
        self.art_version = -1
        self.shown_playing = None

        self.want_visible = False
        self.user_hidden = False
        self.fullscreen_hidden = False
        self.hide_after_fade = False
        self.pointer_inside = False
        self.last_x = self.last_y = -1.0
        self.pressed = None       # the Button, Slider or "art" being pressed
        self.drag_armed = False
        self.dragging = False
        self.moving = False
        self.pos_animating = False
        self.drag_start_ptr = (0.0, 0.0)
        self.drag_start_win = (0, 0)
        self.drag_ptr = None      # the mouse's latest position while dragging, on layer-shell
        self.vel_x = self.vel_y = 0.0
        self.pos = [0.0, 0.0]
        self.pos_v = [0.0, 0.0]
        self.pos_target = (0, 0)

        self.cap_x = self.cap_y = 0
        self.anchor_bottom = False
        self.win_x = self.win_y = None
        # Where the capsule's window area is drawn inside the surface: always
        # 0, 0 unless the surface fills the display.
        self.vx = self.vy = 0
        self.monitor = None
        self.shape_key = None
        self.cursor_name = None

        self.volume_available = False
        self.volume_level = 0.0
        self.muted = False
        self.volume_read_at = 0.0
        self.last_volume_set = 0.0
        self.demo_volume = 0.7
        self.wheel_pending = 0.0
        self.scroll_accum = 0.0

        self.track_peek_until = 0.0
        self.hover_timer = 0
        self.collapse_timer = 0
        self.display_timer = 0
        self.tick_id = 0
        self.ticking = False
        self.frames_until = 0.0
        self.last_frame = 0.0
        self.tick_count = 0
        self.frames = 0
        self.frame_time = 0.0

        media.on_changed.append(self.apply_state)
        media.on_track_changed.append(self._on_track_changed)
        screen.connect("monitors-changed", lambda s: self._on_displays_changed())

    def _anim(self, value):
        a = Anim(value)
        self._anims.append(a)
        return a

    # ---- starting ------------------------------------------------------------

    def start(self):
        self.load_position()
        self.apply_state()
        GLib.timeout_add(250, self._on_tick)
        GLib.timeout_add(66, self._on_eq_tick)

    def shutdown(self):
        self._stop_frames()
        self.hide()

    # ---- geometry ----------------------------------------------------------------

    @property
    def p_h(self):
        return self.sh.value

    def glass_rect(self):
        """The glass's rectangle in window coordinates, and its corner radius."""
        w = lerp(CAP_W, EXP_W, self.sw.value)
        h = lerp(CAP_H, EXP_H, self.sh.value)
        r = min(lerp(CAP_R, EXP_R, clamp01(self.sh.value)), h / 2)
        x = (WIN_W - w) / 2
        y = WIN_H - PAD_BOTTOM - h if self.anchor_bottom else PAD_TOP
        return x, y, w, h, r

    def mini_origin(self):
        x, y, w, h, _ = self.glass_rect()
        return x + (w - CAP_W) / 2, (y + h - CAP_H) if self.anchor_bottom else y

    def full_transform(self):
        """Origin and scale of the expanded player, which grows from 0.9 to
        full size about the edge it's anchored to."""
        x, y, w, h, _ = self.glass_rect()
        fx = x + (w - EXP_W) / 2
        fy = (y + h - EXP_H) if self.anchor_bottom else y
        s = 0.9 + 0.1 * clamp01(self.p_h)
        pivot_y = fy + EXP_H if self.anchor_bottom else fy
        return fx, fy, s, fx + EXP_W / 2, pivot_y

    def to_mini(self, x, y):
        mx, my = self.mini_origin()
        return x - mx, y - my

    def to_full(self, x, y):
        fx, fy, s, px, py = self.full_transform()
        return (x - px) / s + px - fx, (y - py) / s + py - fy

    def in_glass(self, x, y):
        gx, gy, w, h, _ = self.glass_rect()
        return gx <= x < gx + w and gy <= y < gy + h

    @property
    def mini_live(self):
        return self.p_h < 0.4

    @property
    def full_live(self):
        return self.p_h > 0.6

    # ---- drawing ---------------------------------------------------------------------

    def _local(self, handler):
        return lambda widget, event: handler(widget, _Moved(event, self.vx, self.vy))

    def _on_draw(self, widget, cr):
        started = time.monotonic()
        if self.placement.fills_display:
            # Clear wherever was asked to be redrawn (the capsule may have
            # been there a moment ago), then draw it at its place.
            cr.set_operator(cairo.OPERATOR_SOURCE)
            cr.set_source_rgba(0, 0, 0, 0)
            cr.paint()
            cr.translate(self.vx, self.vy)
            cr.rectangle(0, 0, WIN_W, WIN_H)
            cr.clip()
        self.draw_frame(cr, started)
        self.frames += 1
        self.frame_time += time.monotonic() - started
        return True

    def draw_frame(self, cr, now, alpha=None):
        cr.set_operator(cairo.OPERATOR_SOURCE)
        cr.set_source_rgba(0, 0, 0, 0)
        cr.paint()
        cr.set_operator(cairo.OPERATOR_OVER)
        alpha = self.alpha.get(now) if alpha is None else alpha
        if alpha <= 0.002:
            return
        cr.push_group()
        gx, gy, w, h, r = self.glass_rect()
        lift = 1 + 0.035 * self.lift.value
        cx, cy = gx + w / 2, gy + h / 2
        cr.translate(cx, cy)
        cr.scale(lift * self.stretch_x, lift * self.stretch_y)
        cr.translate(-cx, -cy)
        if self.composited:
            lp = self.lift.value
            paint.shadow(cr, gx, gy, w, h, r, 32 + 16 * lp, 10 + 9 * lp, 0.38 + 0.12 * lp, WIN_W, WIN_H)

        cr.save()
        paint.rounded_rect(cr, gx, gy, w, h, r)
        cr.clip()
        paint.glass(cr, gx, gy, w, h, r, Settings.GlassOpacity, self.tint.get(now), TINT_ALPHA)
        mini_alpha = clamp01(1 - self.p_h * 3.2)
        full_alpha = clamp01((self.p_h - 0.4) / 0.5)
        if mini_alpha > 0.002:
            self._with_alpha(cr, mini_alpha, lambda: self._draw_mini(cr, now))
        if full_alpha > 0.002:
            self._with_alpha(cr, full_alpha, lambda: self._draw_full(cr, now))
        cr.restore()

        paint.rims(cr, gx, gy, w, h, r)
        cr.pop_group_to_source()
        cr.paint_with_alpha(alpha)

    @staticmethod
    def _with_alpha(cr, alpha, draw):
        if alpha >= 0.998:
            draw()
            return
        cr.push_group()
        draw()
        cr.pop_group_to_source()
        cr.paint_with_alpha(alpha)

    def _draw_mini(self, cr, now):
        cr.save()
        cr.translate(*self.mini_origin())
        paint.art(cr, self.picture, 7, 7, 32, 16, self.art_alpha.get(now))

        ta = self.text_alpha.get(now)
        width = 231 - 8 - 49
        artist = self.artist_override if self.artist_override is not None else self.artist
        t = paint.text_layout(cr, self.title, 13, bold=True, width=width)
        a = paint.text_layout(cr, artist, 11, width=width)
        th, ah = paint.layout_height(t), paint.layout_height(a)
        top = (CAP_H - th - ah) / 2 - 0.5
        paint.show(cr, t, 49, top, _fg(ta))
        paint.show(cr, a, 49, top + th, _fg(FG2_ALPHA * ta))

        # Four little bars that bounce while music plays.
        playing = self.shown_playing
        cr.set_source_rgba(*FG)
        for i in range(4):
            if playing:
                s = equaliser_bar(now - self.eq_start + i * 0.13, EQ_PERIODS[i], EQ_PEAKS[i])
            else:
                s = self.eq[i].get(now)
            bh = 14 * s
            paint.rounded_rect(cr, 232 + i * 5, 30 - bh, 3, bh, 1.5)
            cr.fill()

        self._draw_button(cr, self.mini_play, now, 11)
        cr.restore()

    def _draw_full(self, cr, now):
        fx, fy, s, px, py = self.full_transform()
        cr.save()
        cr.translate(px, py)
        cr.scale(s, s)
        cr.translate(-px, -py)
        cr.translate(fx, fy)

        aa = self.art_alpha.get(now)
        paint.shadow(cr, 16, 16, 64, 64, 14, 14, 3, 0.35 * aa, EXP_W, EXP_H)
        paint.art(cr, self.picture, 16, 16, 64, 14, aa)

        ta = self.text_alpha.get(now)
        width = 334 - 93
        t = paint.text_layout(cr, self.title, 16, bold=True, width=width)
        a = paint.text_layout(cr, self.artist, 13, width=width)
        al = paint.text_layout(cr, self.album, 11.5, width=width)
        th, ah, alh = paint.layout_height(t), paint.layout_height(a), paint.layout_height(al)
        if not self.album:
            alh = 0
        top = 16 + (64 - th - ah - 1 - alh) / 2
        paint.show(cr, t, 93, top, _fg(ta))
        paint.show(cr, a, 93, top + th + 1, _fg(FG2_ALPHA * ta))
        if self.album:
            paint.show(cr, al, 93, top + th + 1 + ah, _fg(FG2_ALPHA * 0.8 * ta))

        self._draw_button(cr, self.open, now, 12)

        st = self.media.state
        position = st.current_position(now)
        if not self.progress.dragging:
            self.progress.value = position / st.duration if st.duration > 0 else 0.0
        self._draw_slider(cr, self.progress, now)
        if st.duration > 0:
            shown = self.progress.value * st.duration if self.progress.dragging else position
            n = paint.text_layout(cr, format_time(shown), 11)
            paint.show(cr, n, 16, 107, _fg(FG2_ALPHA))
            d = paint.text_layout(cr, format_time(st.duration), 11, width=176, align="right")
            paint.show(cr, d, 368 - 176, 107, _fg(FG2_ALPHA))

        for b, size in ((self.shuffle, 15), (self.prev, 15), (self.play, 16), (self.next, 15), (self.repeat, 15)):
            self._draw_button(cr, b, now, size)

        vol_alpha = 1.0 if self.volume_available else 0.35
        self._with_alpha(cr, vol_alpha, lambda: self._draw_volume_row(cr, now))
        cr.restore()

    def _draw_volume_row(self, cr, now):
        self._draw_button(cr, self.mute, now, 13)
        self._draw_slider(cr, self.vol_slider, now)
        shown = 0.0 if self.muted else self.vol_slider.value
        pct = paint.text_layout(cr, "%d%%" % round(shown * 100), 11, width=34, align="right")
        paint.show(cr, pct, 334, 190 - paint.layout_height(pct) / 2.0, _fg(FG2_ALPHA))

    def _draw_button(self, cr, b, now, icon_size):
        if not b.visible:
            return
        s = b.scale.get(now)
        cr.save()
        cr.translate(b.cx, b.cy)
        cr.scale(s, s)

        def body():
            hover = b.hover.get(now)
            if hover > 0.002:
                cr.arc(0, 0, b.size / 2.0, 0, 6.2832)
                cr.set_source_rgba(1, 1, 1, 40 / 255.0 * hover)
                cr.fill()
            if b.prominent:
                paint.bead(cr, 0, 0, b.size, 1.0)
            pop = b.pop.get(now)
            rgba = _fg(b.pop_alpha.get(now))
            cr.save()
            cr.scale(pop, pop)
            self._draw_icon(cr, b, icon_size, rgba)
            cr.restore()

        self._with_alpha(cr, b.opacity, body)
        cr.restore()

    def _draw_icon(self, cr, b, size, rgba):
        st = self.media.state
        if b is self.mini_play or b is self.play:
            paint.shape_icon(cr, "pause" if self.shown_playing else "play", 0, 0, size, rgba)
        elif b is self.prev or b is self.next:
            paint.shape_icon(cr, b.name, 0, 0, size, rgba)
        elif b is self.repeat:
            paint.line_icon(cr, "repeat_one" if st.repeat == 1 else "repeat", 0, 0, size, rgba)
        elif b is self.mute:
            level = 0.0 if self.muted else self.vol_slider.value
            paint.line_icon(cr, "volume", 0, 0, size, rgba, level=level, muted=self.muted)
        else:
            paint.line_icon(cr, b.name, 0, 0, size, rgba)

    def _draw_slider(self, cr, sl, now):
        g = sl.grow.get(now)
        th = 4 + 2 * g
        mid = sl.y + sl.h / 2
        paint.rounded_rect(cr, sl.x, mid - th / 2, sl.w, th, th / 2)
        cr.set_source_rgba(1, 1, 1, TRACK_ALPHA)
        cr.fill()
        fw = sl.value * sl.w
        if fw > 0.5:
            paint.rounded_rect(cr, sl.x, mid - th / 2, max(fw, th), th, th / 2)
            cr.set_source_rgba(*FG)
            cr.fill()
        if g > 0.01:
            kx = sl.x + fw
            cr.arc(kx, mid + 1, 7, 0, 6.2832)
            cr.set_source_rgba(0, 0, 0, 0.18 * g)
            cr.fill()
            cr.arc(kx, mid, 6, 0, 6.2832)
            cr.set_source_rgba(1, 1, 1, g)
            cr.fill()

    # ---- the frame loop ------------------------------------------------------------------

    def kick(self, ms=0):
        """Draw frames until everything has settled (and for at least ms)."""
        now = time.monotonic()
        self.frames_until = max(self.frames_until, now + ms / 1000.0)
        if not self.ticking and self.get_visible():
            self.ticking = True
            self.last_frame = now
            self.tick_id = self.area.add_tick_callback(self._on_frame)
        self._redraw()

    def _redraw(self, x=0, y=0, w=WIN_W, h=WIN_H):
        """Asks for part of the capsule's window area to be drawn again
        (all of it unless told otherwise)."""
        self.area.queue_draw_area(int(self.vx + x), int(self.vy + y), int(w) + 1, int(h) + 1)

    def _stop_frames(self):
        if self.ticking:
            self.area.remove_tick_callback(self.tick_id)
            self.ticking = False

    def _on_frame(self, widget, clock):
        now = time.monotonic()
        dt = min(0.05, max(0.0, now - self.last_frame))
        self.last_frame = now

        self.sw.step(dt)
        self.sh.step(dt)
        settled = self.sw.settled() and self.sh.settled()
        if settled:
            self.sw.snap()
            self.sh.snap()
        self._step_motion(dt)
        self._update_shape()
        self._redraw()

        if self.hide_after_fade and not self.alpha.busy(now) and not self.want_visible:
            self.ticking = False  # returning False removes this callback
            self._hide_now()
            return False

        busy = (not settled or not self._motion_settled() or now < self.frames_until
                or any(a.busy(now) for a in self._anims))
        if not busy:
            self.ticking = False
            return False
        return True

    def _update_shape(self):
        """Only the glass takes the mouse: clicks around it (on the shadow)
        go through to whatever is underneath."""
        gx, gy, w, h, r = self.glass_rect()
        key = (int(gx), int(gy), int(w), int(h), int(r), self.vx, self.vy)
        if key == self.shape_key:
            return
        self.shape_key = key
        region = paint.rounded_region(gx, gy, w, h, r)
        region.translate(self.vx, self.vy)
        self.input_shape_combine_region(region)
        if not self.composited:
            # Without a compositor there's no see-through, so cut the window
            # to the glass's shape instead.
            self.shape_combine_region(region)

    # ---- showing and hiding ----------------------------------------------------------------

    def set_user_hidden(self, hidden):
        self.user_hidden = hidden
        self.update_visibility()

    def update_visibility(self):
        st = self.media.state
        want = not self.user_hidden and not self.fullscreen_hidden and not (Settings.HideWhenNoMedia and not st.has_session)
        if want == self.want_visible:
            return
        self.want_visible = want
        now = time.monotonic()
        if want:
            self.hide_after_fade = False
            if not self.get_visible():
                self.alpha.set(0.0)
                self.place()
                self.shape_key = None
                self._update_shape()
                self.show_all()
            self.alpha.to(1.0, 220, now)
            self.kick()
        else:
            self._cancel(self, "hover_timer")
            self.alpha.to(0.0, 220, now)
            self.hide_after_fade = True
            self.kick()
            if not self.ticking:
                self._hide_now()

    def _hide_now(self):
        self.hide_after_fade = False
        self._stop_frames()
        self.hide()
        self.sw.snap(0.0)
        self.sh.snap(0.0)
        self.target = 0.0
        self.pointer_inside = False

    # ---- expanding and collapsing -------------------------------------------------------------

    def expand(self):
        if self.want_visible:
            self._set_target(1.0)

    def _set_target(self, t):
        if self.target == t:
            return
        self.target = t
        self.sw.target = self.sh.target = t
        if t > 0.5:
            self.refresh_volume()
        self.kick()

    @staticmethod
    def _cancel(obj, attr):
        source = getattr(obj, attr)
        if source:
            GLib.source_remove(source)
            setattr(obj, attr, 0)

    def _schedule_collapse(self, ms):
        self._cancel(self, "collapse_timer")

        def fire():
            self.collapse_timer = 0
            self._try_collapse()
            return False
        self.collapse_timer = GLib.timeout_add(max(50, int(ms)), fire)

    def _try_collapse(self):
        if self.progress.dragging or self.vol_slider.dragging or self.moving or self.drag_armed:
            return
        if self.pointer_over_glass():
            return
        now = time.monotonic()
        if now < self.track_peek_until:
            self._schedule_collapse((self.track_peek_until - now) * 1000 + 20)
            return
        self._set_target(0.0)

    def _on_track_changed(self):
        if Settings.ExpandOnTrackChange:
            self.peek(Settings.TrackChangeShowMs)

    def peek(self, ms):
        """Expand for a while, then shrink back unless the mouse is on it."""
        if not self.want_visible:
            return
        self.track_peek_until = time.monotonic() + ms / 1000.0
        self.expand()
        self._schedule_collapse(ms)

    def pointer_over_glass(self):
        if not self.get_visible():
            return False
        if self.placement.global_pointer:
            gdk_window = self.get_window()
            if gdk_window is None:
                return False
            px, py = self.placement.pointer(self)
            _, ox, oy = gdk_window.get_origin()
            return self.in_glass(px - ox, py - oy)
        return self.pointer_inside and self.in_glass(self.last_x, self.last_y)

    # ---- media state ----------------------------------------------------------------------------

    def apply_state(self):
        st = self.media.state
        now = time.monotonic()
        if st.title:
            title = st.title
        elif st.has_session:
            title = "Nothing playing"
        else:
            title = (Settings.PreferredApp + " isn't open") if Settings.PreferredApp else "No music app is open"
        if title != self.title and self.title:
            # New song: fade the words in rather than snapping.
            self.text_alpha.to(1.0, 320, now, start=0.15)
        self.title = title
        self.artist = st.artist
        self.album = st.album

        if self.shown_playing is None or self.shown_playing != st.is_playing:
            if self.shown_playing is not None:
                # The new icon pops in (play <-> pause).
                for b in (self.mini_play, self.play):
                    b.pop.to(1.0, 300, now, back_out(0.5), start=0.5)
                    b.pop_alpha.to(1.0, 140, now, start=0.0)
            if st.is_playing:
                self.eq_start = now
            else:
                for i, a in enumerate(self.eq):
                    a.to(0.22, 300, now, start=equaliser_bar(now - self.eq_start + i * 0.13, EQ_PERIODS[i], EQ_PEAKS[i])
                         if self.shown_playing else None)
            self.shown_playing = st.is_playing

        self.mini_play.dimmed = self.play.dimmed = st.has_session and not st.can_play_pause
        self.prev.dimmed = not st.can_previous
        self.next.dimmed = not st.can_next
        self.shuffle.on = st.shuffle
        self.shuffle.dimmed = not st.can_shuffle
        self.repeat.on = st.repeat != 0
        self.repeat.dimmed = not st.can_repeat
        self.progress.enabled = st.can_seek
        self.open.visible = st.can_raise or (not st.has_session and "spotify" in Settings.PreferredApp.lower())

        if st.art_version != self.art_version:
            self.art_version = st.art_version
            self.picture = paint.decode_art(st.art)
            self.art_alpha.to(1.0, 300, now, start=0.25)
            self.tint.to(self.picture.colour, 600, now)
        self.update_visibility()
        if self.get_visible():
            self.kick()

    # ---- the slow tick ------------------------------------------------------------------------------

    def _on_tick(self):
        self.tick_count += 1
        now = time.monotonic()
        visible = self.get_visible()
        if visible and self.p_h > 0.01:
            self._redraw()  # the progress bar and times
        if self.artist_override is not None and now > self.artist_override_until:
            self.artist_override = None
            self._redraw()

        # If the mouse left without a leave event, still collapse.
        if self.target > 0.5 and not self.collapse_timer and not self.moving and not self.drag_armed \
                and not self.pointer_over_glass():
            self._schedule_collapse(Settings.CollapseDelayMs)

        if self.tick_count % 4 == 0 and Settings.HideDuringFullScreen and self.get_window() is not None:
            mon = self._monitor_of_capsule()
            fs = mon is not None and self.placement.fullscreen_on(self, mon)
            if fs != self.fullscreen_hidden:
                self.fullscreen_hidden = fs
                self.update_visibility()
        if self.tick_count % 8 == 0 and visible:
            self.placement.keep_on_top(self)
            if self.target > 0.5 and not self.vol_slider.dragging:
                self.refresh_volume()
        return True

    def _on_eq_tick(self):
        # The bars look just as lively at 15 frames a second, and only their
        # own little area is redrawn.
        if self.shown_playing and self.get_visible() and not self.ticking and self.p_h < 0.3:
            mx, my = self.mini_origin()
            self._redraw(mx + 230, my + 14, 22, 18)
        return True

    # ---- volume ------------------------------------------------------------------------------------

    def refresh_volume(self, then=None):
        if self.media.demo:
            # The demo song has its own pretend volume, so the real app's is
            # neither shown nor changed.
            self._on_volume((self.demo_volume, False), then)
            return
        target = self.media.volume_target()
        if target is None or not self.volume.available:
            self._on_volume(None, then)
            return
        self.volume.refresh(target, lambda result: self._on_volume(result, then))

    def _on_volume(self, result, then=None):
        self.volume_available = result is not None
        if result is not None and not self.vol_slider.dragging:
            self.volume_level, self.muted = result
            self.vol_slider.value = 0.0 if self.muted else self.volume_level
            self.volume_read_at = time.monotonic()
        self._redraw()
        if then is not None:
            then()

    def _set_volume(self, v, final):
        if not self.volume_available:
            return
        self.volume_level = v
        self.muted = False
        self.vol_slider.value = v
        now = time.monotonic()
        if self.media.demo:
            self.demo_volume = v
            return
        target = self.media.volume_target()
        if target is not None and (final or now - self.last_volume_set > 0.04):
            self.last_volume_set = now
            self.volume.set_level(target, v)
        self.volume_read_at = now

    def _toggle_mute(self):
        if not self.volume_available or self.media.demo:
            return
        target = self.media.volume_target()
        if target is not None:
            self.volume.set_mute(target, not self.muted, lambda result: self._on_volume(result))

    def _wheel(self, notches):
        def apply():
            amount = self.wheel_pending
            self.wheel_pending = 0.0
            if not self.volume_available or amount == 0:
                return
            v = clamp01((0.0 if self.muted else self.volume_level) + 0.05 * amount)
            self._set_volume(v, True)
            if self.target < 0.5:
                self.artist_override = "Volume %d%%" % round(v * 100)
                self.artist_override_until = time.monotonic() + 1.4
            self._redraw()

        stale = time.monotonic() - self.volume_read_at > 2
        self.wheel_pending += notches
        if stale and self.wheel_pending == notches:
            self.refresh_volume(apply)
        elif not stale:
            apply()

    # ---- the mouse ----------------------------------------------------------------------------------------

    def _control_at(self, x, y):
        """The button, slider or cover art under a point in window coordinates."""
        if not self.in_glass(x, y):
            return None
        if self.mini_live:
            lx, ly = self.to_mini(x, y)
            if self.mini_play.contains(lx, ly):
                return self.mini_play
            if 7 <= lx <= 39 and 7 <= ly <= 39:
                return "art"
        elif self.full_live:
            lx, ly = self.to_full(x, y)
            for b in self.full_buttons:
                if b.contains(lx, ly):
                    if b is self.mute and not self.volume_available:
                        return None
                    return b
            if self.progress.contains(lx, ly):
                return self.progress
            if self.volume_available and self.vol_slider.contains(lx, ly):
                return self.vol_slider
            if 16 <= lx <= 80 and 16 <= ly <= 80:
                return "art"
        return None

    def _in_play_zone(self, x, y):
        """While the capsule is small, the play/pause end of it is a plain
        button: resting there doesn't expand anything, so the button stays
        put to be clicked. The zone starts a little left of the button so the
        mouse can arrive from the side without setting off the expand."""
        if self.target > 0.5:
            return False
        lx, _ = self.to_mini(x, y)
        return lx >= self.mini_play.cx - self.mini_play.size / 2 - 12

    def _update_hover_intent(self, x, y):
        if self.drag_armed or self.dragging or self.target >= 1:
            return
        if self._in_play_zone(x, y):
            self._cancel(self, "hover_timer")
        elif not self.hover_timer:
            def fire():
                self.hover_timer = 0
                self.expand()
                return False
            self.hover_timer = GLib.timeout_add(Settings.HoverExpandDelayMs, fire)

    def _update_hover(self, x, y):
        now = time.monotonic()
        under = None if self.dragging else self._control_at(x, y)
        if isinstance(self.pressed, Slider):
            under = self.pressed
        for b in self.mini_buttons + self.full_buttons:
            hovered = b is under and not b.dimmed
            if hovered != b.hovered:
                b.hovered = hovered
                b.hover.to(1.0 if hovered else 0.0, 160, now)
                self.kick()
        for s in (self.progress, self.vol_slider):
            hovered = s is under
            if hovered != s.hovered:
                s.hovered = hovered
                if not s.dragging:
                    s.grow.to(1.0 if hovered else 0.0, 180, now)
                self.kick()
        clickable = under is not None and not (isinstance(under, Button) and under.dimmed)
        self._set_cursor("pointer" if clickable else None)

    def _set_cursor(self, name):
        if name == self.cursor_name:
            return
        self.cursor_name = name
        gdk_window = self.area.get_window()
        if gdk_window is not None:
            cursor = Gdk.Cursor.new_from_name(self.get_display(), name) if name else None
            gdk_window.set_cursor(cursor)

    def _on_enter(self, widget, event):
        if event.detail == Gdk.NotifyType.INFERIOR:
            return False
        self.pointer_inside = True
        self.last_x, self.last_y = event.x, event.y
        self._cancel(self, "collapse_timer")
        if self.in_glass(event.x, event.y):
            self._update_hover_intent(event.x, event.y)
        return False

    def _on_leave(self, widget, event):
        if event.detail == Gdk.NotifyType.INFERIOR:
            return False
        self.pointer_inside = False
        if self.pressed is not None or self.drag_armed:
            return False
        self._cancel(self, "hover_timer")
        self._update_hover(-1, -1)
        self._schedule_collapse(Settings.CollapseDelayMs)
        return False

    def _on_motion(self, widget, event):
        self.last_x, self.last_y = event.x, event.y
        if self.in_glass(event.x, event.y):
            self.pointer_inside = True
            self._cancel(self, "collapse_timer")
            self._update_hover_intent(event.x, event.y)
        self._update_hover(event.x, event.y)

        if isinstance(self.pressed, Slider):
            self._slider_to(self.pressed, event.x, event.y, final=False)
            return True
        if self.drag_armed and not self.dragging:
            ptr = self._drag_pointer(event)
            if abs(ptr[0] - self.drag_start_ptr[0]) + abs(ptr[1] - self.drag_start_ptr[1]) > 4:
                self._begin_drag()
        if self.dragging and not self.placement.global_pointer:
            self.drag_ptr = self._drag_pointer(event)
        return True

    def _drag_pointer(self, event):
        if self.placement.global_pointer:
            return event.x_root, event.y_root
        # Wayland only gives positions on the surface. It fills the display
        # and never moves, so those are as good as positions on the display.
        ox, oy = self.placement.origin()
        raw = getattr(event, "raw", event)
        return ox + raw.x, oy + raw.y

    def _on_press(self, widget, event):
        if event.type != Gdk.EventType.BUTTON_PRESS:
            return True  # ignore the extra events for double clicks
        if event.button == 3:
            if self.menu_requested is not None and self.in_glass(event.x, event.y):
                self.menu_requested(getattr(event, "raw", event))
            return True
        if event.button != 1 or not self.in_glass(event.x, event.y):
            return False
        now = time.monotonic()
        control = self._control_at(event.x, event.y)
        self.pressed = control
        if isinstance(control, Button):
            if not control.dimmed:
                control.scale.to(0.84, 90, now, quad_out)
                self.kick()
        elif isinstance(control, Slider):
            control.dragging = True
            control.grow.to(1.0, 180, now)
            self._slider_to(control, event.x, event.y, final=False)
        elif control is None:
            self.drag_armed = True
            self.drag_start_ptr = self._drag_pointer(event)
            self.drag_start_win = (self.win_x or 0, self.win_y or 0)
        return True

    def _on_release(self, widget, event):
        if event.button != 1:
            return False
        now = time.monotonic()
        control = self.pressed
        self.pressed = None
        if isinstance(control, Button):
            control.scale.to(1.0, 520, now, elastic_out(2, 6))
            self.kick()
            if not control.dimmed and self._control_at(event.x, event.y) is control:
                self._click(control)
        elif isinstance(control, Slider):
            self._slider_to(control, event.x, event.y, final=True)
            control.dragging = False
            if not control.hovered:
                control.grow.to(0.0, 180, now)
            self.kick()
        elif control == "art":
            if self._control_at(event.x, event.y) == "art":
                self.media.raise_app()
        elif self.drag_armed:
            was_dragging = self.dragging
            self.drag_armed = False
            if was_dragging:
                self._end_drag()
            else:
                self.expand()
        if not self.pointer_over_glass():
            self._schedule_collapse(Settings.CollapseDelayMs)
        return True

    def _click(self, b):
        m = self.media
        if b is self.mini_play or b is self.play:
            m.play_pause()
        elif b is self.next:
            m.next()
        elif b is self.prev:
            m.previous()
        elif b is self.shuffle:
            m.toggle_shuffle()
        elif b is self.repeat:
            m.cycle_repeat()
        elif b is self.open:
            m.raise_app()
        elif b is self.mute:
            self._toggle_mute()

    def _slider_to(self, sl, x, y, final):
        lx, _ = self.to_full(x, y)
        sl.value = sl.value_at(lx)
        if sl is self.progress:
            if final:
                self.media.seek(sl.value * self.media.state.duration)
        else:
            self._set_volume(sl.value, final)
        self._redraw()

    def _on_scroll(self, widget, event):
        notches = 0.0
        if event.direction == Gdk.ScrollDirection.UP:
            notches = 1
        elif event.direction == Gdk.ScrollDirection.DOWN:
            notches = -1
        elif event.direction == Gdk.ScrollDirection.SMOOTH:
            _, _dx, dy = event.get_scroll_deltas()
            self.scroll_accum -= dy
            notches = int(self.scroll_accum)
            self.scroll_accum -= notches
        if notches:
            self._wheel(notches)
        return True

    def _on_tooltip(self, widget, x, y, keyboard, tooltip):
        control = self._control_at(x - self.vx, y - self.vy)
        st = self.media.state
        app = st.app_name or "the app"
        text = None
        if control is self.shuffle:
            text = "Shuffle on" if st.shuffle else "Shuffle off"
        elif control is self.repeat:
            text = ("Repeat off", "Repeat this song", "Repeat all")[st.repeat]
        elif control is self.open or (control == "art" and (st.can_raise or not st.has_session)):
            text = "Open " + (app if st.has_session else Settings.PreferredApp)
        elif control is self.mute:
            text = ("Unmute " if self.muted else "Mute ") + app
        if text is None:
            return False
        tooltip.set_text(text)
        return True

    # ---- moving -----------------------------------------------------------------------------------------
    # Dragging is done by hand: every frame the window is moved to follow the
    # mouse. While held, the capsule lifts slightly and stretches in the
    # direction it's moving. Dropped near the top centre of a display, it
    # glides into place.

    def _begin_drag(self):
        self.dragging = True
        self.moving = True
        self.pos_animating = False
        self._cancel(self, "hover_timer")
        self._cancel(self, "collapse_timer")
        self.vel_x = self.vel_y = 0.0
        self.drag_ptr = None
        self.lift.target = 1.0
        self._set_cursor("grabbing")
        self.kick()

    def _end_drag(self):
        self.dragging = False
        self.drag_ptr = None
        self.lift.target = 0.0
        self._on_drag_ended()
        self.moving = self.pos_animating
        self._set_cursor(None)
        self.kick(500)

    def _step_motion(self, dt):
        if self.dragging:
            if self.placement.global_pointer:
                px, py = self.placement.pointer(self)
            else:
                px, py = self.drag_ptr or self.drag_start_ptr
            nx = self.drag_start_win[0] + px - self.drag_start_ptr[0]
            ny = self.drag_start_win[1] + py - self.drag_start_ptr[1]
            nx, ny = int(round(nx)), int(round(ny))
            if dt > 0:
                self.vel_x = self.vel_x * 0.6 + 0.4 * (nx - self.win_x) / dt
                self.vel_y = self.vel_y * 0.6 + 0.4 * (ny - self.win_y) / dt
            self._move_window(nx, ny, None)
        elif self.pos_animating:
            h = dt / 4
            for _ in range(4):
                for i in (0, 1):
                    self.pos_v[i] += (260 * (self.pos_target[i] - self.pos[i]) - 26 * self.pos_v[i]) * h
                    self.pos[i] += self.pos_v[i] * h
            self.vel_x, self.vel_y = self.pos_v
            if all(abs(self.pos_target[i] - self.pos[i]) < 0.5 and abs(self.pos_v[i]) < 20 for i in (0, 1)):
                self.pos_animating = False
                self.moving = False
                self._move_window(self.pos_target[0], self.pos_target[1], None)
            else:
                self._move_window(int(round(self.pos[0])), int(round(self.pos[1])), None)
        else:
            decay = 2.718281828 ** (-dt * 12)
            self.vel_x *= decay
            self.vel_y *= decay

        self.lift.step(dt)
        # Stretch along the direction of travel, squeeze across it.
        ax = min(abs(self.vel_x) / 4500, 0.045)
        ay = min(abs(self.vel_y) / 4500, 0.045)
        tx, ty = 1 + ax - ay * 0.5, 1 + ay - ax * 0.5
        k = min(1.0, dt * 14)
        self.stretch_x += (tx - self.stretch_x) * k
        self.stretch_y += (ty - self.stretch_y) * k

    def _motion_settled(self):
        return (not self.dragging and not self.pos_animating
                and abs(self.lift.value - self.lift.target) < 0.002 and abs(self.lift.velocity) < 0.01
                and abs(self.stretch_x - 1) < 0.001 and abs(self.stretch_y - 1) < 0.001)

    def _move_window(self, x, y, monitor):
        if x == self.win_x and y == self.win_y and monitor is None:
            return
        self.win_x, self.win_y = x, y
        self.placement.move(self, x, y, monitor)
        if self.placement.fills_display:
            self._redraw()  # where it was
            ox, oy = self.placement.origin()
            self.vx, self.vy = int(x - ox), int(y - oy)
            self._redraw()
            self._update_shape()

    def _glass_on_screen(self):
        gx, gy, w, h, _ = self.glass_rect()
        return (self.win_x or 0) + gx, (self.win_y or 0) + gy, w, h

    def _monitor_of_capsule(self):
        gx, gy, w, h = self._glass_on_screen()
        return placing.monitor_at(self.get_display(), gx + w / 2, gy + h / 2)

    def _on_drag_ended(self):
        gx, gy, w, h = self._glass_on_screen()
        cx, cy = gx + w / 2, gy + h / 2
        mon = placing.monitor_at(self.get_display(), cx, cy)
        geo = placing.geometry(mon)
        area = self.placement.usable_area(mon)
        snap_x = area.x + area.width / 2.0
        snap_y = area.y + Settings.TopOffset
        snap = abs(cx - snap_x) < 48 and abs(gy - snap_y) < 48

        # First re-anchor without visibly moving anything (top edge in the
        # upper half of a display, bottom edge in the lower half)...
        self.anchor_bottom = not snap and cy > geo.y + geo.height / 2.0
        self.cap_x = int(round(cx))
        self.cap_y = int(round(gy + h if self.anchor_bottom else gy))
        self.place()
        # ...then glide into place if it was dropped near the top centre.
        if snap:
            self.cap_x, self.cap_y = int(round(snap_x)), int(round(snap_y))
            self.place(glide=True)
        self.save_position()

    def reset_position(self):
        """Back to the top centre of whichever display the capsule is on now."""
        mon = self._monitor_of_capsule() if self.win_x is not None else None
        self._set_top_centre(mon or self._primary_monitor())
        self.save_position()
        self.place(glide=self.get_visible())
        self.kick(300)

    def place(self, glide=False):
        mon = placing.monitor_at(self.get_display(), self.cap_x, self.cap_y + (-1 if self.anchor_bottom else 1))
        left = int(round(self.cap_x - WIN_W / 2.0))
        if self.anchor_bottom:
            top = int(round(self.cap_y - (WIN_H - PAD_BOTTOM)))
        else:
            top = int(round(self.cap_y - PAD_TOP))
        self.shape_key = None
        if glide and self.win_x is not None and mon == getattr(self.placement, "monitor", mon):
            self.pos = [float(self.win_x), float(self.win_y)]
            self.pos_v = [0.0, 0.0]
            self.pos_target = (left, top)
            self.pos_animating = True
            self.moving = True
            self.kick()
        else:
            self.pos_animating = False
            self._move_window(left, top, mon)
            self.kick()

    def _primary_monitor(self):
        display = self.get_display()
        return display.get_primary_monitor() or display.get_monitor(0)

    def _set_top_centre(self, mon):
        area = self.placement.usable_area(mon)
        self.cap_x = int(area.x + area.width / 2)
        self.cap_y = int(area.y + Settings.TopOffset)
        self.anchor_bottom = False

    def _on_displays_changed(self):
        # Displays were added, removed or rearranged (docking, undocking).
        # Re-check the saved spot: if its display is gone, use the top centre
        # of the main display for now; the saved spot is kept, so the capsule
        # goes back there when that display returns.
        self._cancel(self, "display_timer")

        def fire():
            self.display_timer = 0
            if not self.dragging:
                self.load_position()
                self.place()
            return False
        self.display_timer = GLib.timeout_add(700, fire)

    def _position_file(self):
        return os.path.join(paths.state_dir(), "position.json")

    def load_position(self):
        self._set_top_centre(self._primary_monitor())
        try:
            with open(self._position_file(), encoding="utf-8") as f:
                saved = json.load(f)
        except (OSError, ValueError):
            return
        try:
            if saved.get("backend") != self.placement.name:
                return  # X11 and layer-shell measure positions differently
            x, y = int(saved["x"]), int(saved["y"])
            bottom = bool(saved.get("anchor_bottom", False))
        except (KeyError, TypeError, ValueError):
            return
        # Only use it if that spot is still on a connected display.
        if not any(placing.contains(m, x, y) for m in placing.all_monitors(self.get_display())):
            return
        self.cap_x, self.cap_y, self.anchor_bottom = x, y, bottom

    def save_position(self):
        try:
            os.makedirs(paths.state_dir(), exist_ok=True)
            with open(self._position_file(), "w", encoding="utf-8") as f:
                json.dump({"x": self.cap_x, "y": self.cap_y, "anchor_bottom": self.anchor_bottom,
                           "backend": self.placement.name}, f)
        except OSError as e:
            log.error(e, "saving the position")

    # ---- troubleshooting ----------------------------------------------------------------------------------

    def save_snapshot(self, path):
        """Saves a picture of the capsule as it looks now (expanded or not),
        on a transparent background, plus a .txt of what it's doing."""
        scale = 2
        surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, WIN_W * scale, WIN_H * scale)
        cr = cairo.Context(surface)
        cr.scale(scale, scale)
        self.draw_frame(cr, time.monotonic(), alpha=1.0)
        surface.write_to_png(path)
        st = self.media.state
        gx, gy, w, h = self._glass_on_screen()
        avg = self.frame_time / self.frames * 1000 if self.frames else 0.0
        lines = [
            "window=%s,%s %dx%d glass=%d,%d %dx%d anchor=%s placement=%s composited=%s"
            % (self.win_x, self.win_y, WIN_W, WIN_H, gx, gy, w, h,
               "bottom" if self.anchor_bottom else "top", self.placement.name, self.composited),
            "visible=%s target=%s frames=%d avgMs=%.2f pointerInside=%s"
            % (self.get_visible(), self.target, self.frames, avg, self.pointer_inside),
            "title=%s app=%s (%s) playing=%s shuffle=%s repeat=%s demo=%s"
            % (st.title, st.app_id, st.app_name, st.is_playing, st.shuffle, st.repeat, self.media.demo),
            "volume=%s" % (("%.2f" % self.volume_level + (" (muted)" if self.muted else ""))
                           if self.volume_available else "unavailable"),
            "players=%s" % ", ".join(sorted(p.short for p in self.media.players.values())),
        ]
        with open(os.path.splitext(path)[0] + ".txt", "w", encoding="utf-8") as f:
            f.write("\n".join(lines) + "\n")
