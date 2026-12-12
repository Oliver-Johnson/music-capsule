"""Drawing: the glass, its shadow and rims, icons, text and cover art. All
of it is drawn with cairo, so it looks the same on every desktop."""

import io
import math

import cairo
from gi.repository import Gdk, GdkPixbuf, GLib, Pango, PangoCairo

from . import log
from .state import dominant_colour

WHITE = (1.0, 1.0, 1.0)
FONT_FAMILY = "Sans"


def set_font_family(name):
    global FONT_FAMILY
    if name:
        FONT_FAMILY = name


# ---- shapes ------------------------------------------------------------------

def rounded_rect(cr, x, y, w, h, r):
    r = max(0.0, min(r, w / 2, h / 2))
    cr.new_sub_path()
    cr.arc(x + w - r, y + r, r, -math.pi / 2, 0)
    cr.arc(x + w - r, y + h - r, r, 0, math.pi / 2)
    cr.arc(x + r, y + h - r, r, math.pi / 2, math.pi)
    cr.arc(x + r, y + r, r, math.pi, 3 * math.pi / 2)
    cr.close_path()


def rounded_region(x, y, w, h, r):
    """A rounded rectangle as a region (strips of whole pixels), for the
    part of the window that takes the mouse."""
    x, y, w, h = int(round(x)), int(round(y)), int(round(w)), int(round(h))
    r = int(max(0, min(r, w / 2, h / 2)))
    rects = []
    for j in range(r):
        dy = r - j - 0.5
        inset = int(math.ceil(r - math.sqrt(max(0.0, r * r - dy * dy))))
        rects.append(cairo.RectangleInt(x + inset, y + j, w - 2 * inset, 1))
        rects.append(cairo.RectangleInt(x + inset, y + h - 1 - j, w - 2 * inset, 1))
    rects.append(cairo.RectangleInt(x, y + r, w, max(0, h - 2 * r)))
    return cairo.Region([q for q in rects if q.width > 0 and q.height > 0])


def _gradient(x0, y0, x1, y1, stops):
    g = cairo.LinearGradient(x0, y0, x1, y1)
    for offset, (r, gr, b, a) in stops:
        g.add_color_stop_rgba(offset, r / 255.0, gr / 255.0, b / 255.0, a / 255.0)
    return g


# ---- the glass -----------------------------------------------------------------

def shadow(cr, x, y, w, h, r, blur, depth, opacity, width, height):
    """A soft shadow below the glass, drawn as rings that fade outwards. It's
    kept out from under the glass, which is see-through."""
    cr.save()
    cr.rectangle(-width, -height, 3 * width, 3 * height)
    rounded_rect(cr, x, y, w, h, r)
    cr.set_fill_rule(cairo.FILL_RULE_EVEN_ODD)
    cr.clip()
    steps = 12
    spread = blur / 2.0
    alpha = 1 - (1 - opacity) ** (1.0 / steps)
    cr.set_source_rgba(0, 0, 0, alpha)
    for i in range(steps):
        e = spread * (1 - i / float(steps))
        rounded_rect(cr, x - e, y + depth - e, w + 2 * e, h + 2 * e, r + e)
        cr.fill()
    cr.restore()


def glass(cr, x, y, w, h, r, opacity, tint, tint_alpha):
    """Smoked glass, tinted with the cover's colour, with a sheen at the top.
    Needs the glass's rounded rectangle as the clip."""
    cr.set_source_rgba(26 / 255.0, 26 / 255.0, 34 / 255.0, opacity)
    cr.paint()
    tr, tg, tb = tint
    cr.set_source(_gradient(x, y + 0.2 * h, x + w, y + 0.8 * h,
                            [(0, (tr, tg, tb, tint_alpha)), (0.8, (tr, tg, tb, 0))]))
    cr.paint()
    cr.set_source(_gradient(x, y, x, y + h, [(0, (255, 255, 255, 62)), (0.45, (255, 255, 255, 10)),
                                             (0.6, (255, 255, 255, 0)), (1, (255, 255, 255, 16))]))
    cr.paint()


def rims(cr, x, y, w, h, r):
    """Outer rim: bright along the top where the light hits, fainter at the
    sides, and a softer bounce of light along the bottom. The inner rim, one
    pixel in, gives the edge some thickness."""
    cr.set_line_width(1)
    rounded_rect(cr, x + 0.5, y + 0.5, w - 1, h - 1, r - 0.5)
    cr.set_source(_gradient(x + 0.2 * w, y, x + 0.8 * w, y + h,
                            [(0, (255, 255, 255, 235)), (0.35, (255, 255, 255, 60)),
                             (0.65, (255, 255, 255, 30)), (1, (255, 255, 255, 150))]))
    cr.stroke()
    rounded_rect(cr, x + 1.5, y + 1.5, w - 3, h - 3, max(0, r - 1.5))
    cr.set_source(_gradient(x, y, x, y + h, [(0, (255, 255, 255, 70)), (0.3, (255, 255, 255, 0)),
                                             (0.75, (255, 255, 255, 0)), (1, (255, 255, 255, 45))]))
    cr.stroke()


def bead(cr, cx, cy, size, alpha):
    """The glass bead behind a play button: a lighter fill and a bright top rim."""
    r = size / 2.0
    cr.arc(cx, cy, r - 0.5, 0, 2 * math.pi)
    cr.set_source_rgba(1, 1, 1, 52 / 255.0 * alpha)
    cr.fill_preserve()
    cr.set_line_width(1)
    cr.set_source(_gradient(cx, cy - r, cx, cy + r, [(0, (255, 255, 255, 200 * alpha)),
                                                     (0.55, (255, 255, 255, 30 * alpha)),
                                                     (1, (255, 255, 255, 90 * alpha))]))
    cr.stroke()


# ---- icons -----------------------------------------------------------------------
# Play, pause, next and previous are solid, slightly rounded shapes (the same
# outlines as the Windows version). The rest are drawn as lines in a 16 by 16
# box.

_SHAPES = {
    "play": [[(1, 0), (1, 12), (11, 6)]],
    "pause": [[(1.5, 0.5), (4, 0.5), (4, 11.5), (1.5, 11.5)], [(8, 0.5), (10.5, 0.5), (10.5, 11.5), (8, 11.5)]],
    "next": [[(0.5, 0.5), (0.5, 11.5), (8.5, 6)], [(10, 0.5), (11.5, 0.5), (11.5, 11.5), (10, 11.5)]],
    "previous": [[(11.5, 0.5), (11.5, 11.5), (3.5, 6)], [(0.5, 0.5), (2, 0.5), (2, 11.5), (0.5, 11.5)]],
}


def shape_icon(cr, name, cx, cy, size, rgba):
    polys = _SHAPES[name]
    xs = [p[0] for poly in polys for p in poly]
    ys = [p[1] for poly in polys for p in poly]
    bw, bh = max(xs) - min(xs), max(ys) - min(ys)
    s = size / max(bw, bh)
    ox = cx - (min(xs) + bw / 2) * s
    oy = cy - (min(ys) + bh / 2) * s
    for poly in polys:
        cr.move_to(ox + poly[0][0] * s, oy + poly[0][1] * s)
        for px, py in poly[1:]:
            cr.line_to(ox + px * s, oy + py * s)
        cr.close_path()
    cr.set_source_rgba(*rgba)
    cr.set_line_width(1.4)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    cr.fill_preserve()
    cr.stroke()


def line_icon(cr, name, cx, cy, size, rgba, level=1.0, muted=False):
    cr.save()
    s = size / 16.0
    cr.translate(cx - 8 * s, cy - 8 * s)
    cr.scale(s, s)
    cr.set_source_rgba(*rgba)
    cr.set_line_width(1.35)
    cr.set_line_cap(cairo.LINE_CAP_ROUND)
    cr.set_line_join(cairo.LINE_JOIN_ROUND)
    if name == "shuffle":
        cr.move_to(1, 4.5)
        cr.line_to(3.5, 4.5)
        cr.curve_to(7.5, 4.5, 8.5, 11.5, 12.5, 11.5)
        cr.line_to(14.5, 11.5)
        cr.move_to(1, 11.5)
        cr.line_to(3.5, 11.5)
        cr.curve_to(7.5, 11.5, 8.5, 4.5, 12.5, 4.5)
        cr.line_to(14.5, 4.5)
        cr.move_to(12.5, 2.5)
        cr.line_to(14.5, 4.5)
        cr.line_to(12.5, 6.5)
        cr.move_to(12.5, 9.5)
        cr.line_to(14.5, 11.5)
        cr.line_to(12.5, 13.5)
        cr.stroke()
    elif name in ("repeat", "repeat_one"):
        cr.move_to(12, 4)
        cr.line_to(5, 4)
        cr.arc_negative(5, 7, 3, -math.pi / 2, math.pi)
        cr.line_to(2, 9)
        cr.arc_negative(5, 9, 3, math.pi, math.pi / 2)
        cr.line_to(11, 12)
        cr.arc_negative(11, 9, 3, math.pi / 2, 0)
        cr.line_to(14, 7.5)
        cr.move_to(10, 2)
        cr.line_to(12, 4)
        cr.line_to(10, 6)
        cr.stroke()
        if name == "repeat_one":
            cr.set_line_width(1.2)
            cr.move_to(7, 7.2)
            cr.line_to(8.4, 6.2)
            cr.line_to(8.4, 10.2)
            cr.stroke()
    elif name == "volume":
        cr.move_to(1.5, 6)
        cr.line_to(4, 6)
        cr.line_to(7.5, 2.8)
        cr.line_to(7.5, 13.2)
        cr.line_to(4, 10)
        cr.line_to(1.5, 10)
        cr.close_path()
        cr.fill_preserve()
        cr.stroke()
        if muted or level <= 0.001:
            cr.move_to(10.5, 5.5)
            cr.line_to(15, 10.5)
            cr.move_to(15, 5.5)
            cr.line_to(10.5, 10.5)
            cr.stroke()
        else:
            waves = 1 if level < 0.34 else (2 if level < 0.67 else 3)
            for i in range(waves):
                cr.new_sub_path()
                cr.arc(7.5, 8, 3 + 2.6 * i, -math.pi / 4, math.pi / 4)
                cr.stroke()
    elif name == "open":
        cr.move_to(7, 3)
        cr.line_to(4, 3)
        cr.arc_negative(4, 5, 2, -math.pi / 2, math.pi)
        cr.line_to(2, 12)
        cr.arc_negative(4, 12, 2, math.pi, math.pi / 2)
        cr.line_to(11, 14)
        cr.arc_negative(11, 12, 2, math.pi / 2, 0)
        cr.line_to(13, 9)
        cr.move_to(8, 8)
        cr.line_to(14, 2)
        cr.move_to(9.5, 2)
        cr.line_to(14, 2)
        cr.line_to(14, 6.5)
        cr.stroke()
    elif name == "music":
        cr.arc(4.8, 12, 2.3, 0, 2 * math.pi)
        cr.fill()
        cr.arc(11.6, 10.4, 2.3, 0, 2 * math.pi)
        cr.fill()
        cr.set_line_width(1.5)
        cr.move_to(7, 12)
        cr.line_to(7, 3.6)
        cr.line_to(13.8, 2)
        cr.line_to(13.8, 10.4)
        cr.stroke()
    cr.restore()


# ---- text --------------------------------------------------------------------------

_fonts = {}


def _font(size, bold):
    key = (FONT_FAMILY, size, bold)
    desc = _fonts.get(key)
    if desc is None:
        desc = Pango.FontDescription()
        desc.set_family(FONT_FAMILY)
        desc.set_absolute_size(size * Pango.SCALE)
        desc.set_weight(Pango.Weight.SEMIBOLD if bold else Pango.Weight.NORMAL)
        _fonts[key] = desc
    return desc


def text_layout(cr, text, size, bold=False, width=None, align="left"):
    layout = PangoCairo.create_layout(cr)
    layout.set_font_description(_font(size, bold))
    layout.set_single_paragraph_mode(True)
    if width is not None:
        layout.set_width(int(max(1, width) * Pango.SCALE))
        layout.set_ellipsize(Pango.EllipsizeMode.END)
    if align == "right":
        layout.set_alignment(Pango.Alignment.RIGHT)
    elif align == "center":
        layout.set_alignment(Pango.Alignment.CENTER)
    layout.set_text(text or "", -1)
    return layout


def layout_height(layout):
    return layout.get_pixel_size()[1]


def show(cr, layout, x, y, rgba):
    cr.move_to(x, y)
    cr.set_source_rgba(*rgba)
    PangoCairo.show_layout(cr, layout)


# ---- cover art -----------------------------------------------------------------------

PLACEHOLDER_TINT = (140, 100, 230)


class Art:
    """Decoded cover art, ready to draw, and its colour."""

    def __init__(self, surface=None, colour=PLACEHOLDER_TINT):
        self.surface = surface
        self.colour = colour


def decode_art(data):
    if not data:
        return Art()
    try:
        loader = GdkPixbuf.PixbufLoader()
        loader.write(data)
        loader.close()
        pb = loader.get_pixbuf()
        if pb is None:
            return Art()
        w, h = pb.get_width(), pb.get_height()
        if max(w, h) > 192:
            s = 192.0 / max(w, h)
            pb = pb.scale_simple(max(1, int(w * s)), max(1, int(h * s)), GdkPixbuf.InterpType.BILINEAR)
        small = pb.scale_simple(24, 24, GdkPixbuf.InterpType.BILINEAR)
        colour = dominant_colour(small.get_pixels(), 24, 24, small.get_rowstride(), small.get_n_channels())
        surface = Gdk.cairo_surface_create_from_pixbuf(pb, 1, None)
        return Art(surface, colour)
    except (GLib.Error, ValueError, TypeError) as e:
        log.error(e, "decoding cover art")
        return Art()


def art(cr, picture, x, y, size, radius, alpha):
    cr.save()
    rounded_rect(cr, x, y, size, size, radius)
    cr.clip()
    if picture is not None and picture.surface is not None:
        sw, sh = picture.surface.get_width(), picture.surface.get_height()
        s = size / float(min(sw, sh))
        cr.translate(x + (size - sw * s) / 2, y + (size - sh * s) / 2)
        cr.scale(s, s)
        cr.set_source_surface(picture.surface, 0, 0)
        cr.get_source().set_filter(cairo.FILTER_GOOD)
        cr.paint_with_alpha(alpha)
    else:
        cr.set_source(_gradient(x, y, x + size, y + size, [(0, (126, 87, 255, 255 * alpha)),
                                                           (1, (255, 93, 143, 255 * alpha))]))
        cr.paint()
        line_icon(cr, "music", x + size / 2, y + size / 2, size * 0.42, (1, 1, 1, alpha))
    cr.restore()


def demo_art():
    """Cover art for the demo song: a sunset over a striped horizon."""
    size = 300
    surface = cairo.ImageSurface(cairo.FORMAT_ARGB32, size, size)
    cr = cairo.Context(surface)
    cr.set_source(_gradient(0, 0, 0, size, [(0, (34, 18, 82, 255)), (0.6, (214, 50, 140, 255)),
                                            (1, (255, 150, 80, 255))]))
    cr.paint()
    sx, sy, sd = size * 0.22, size * 0.30, size * 0.56
    cr.arc(sx + sd / 2, sy + sd / 2, sd / 2, 0, 2 * math.pi)
    cr.set_source(_gradient(0, sy, 0, sy + sd, [(0, (255, 240, 150, 255)), (1, (255, 90, 120, 255))]))
    cr.fill()
    # Gaps across the lower half of the sun, wider towards the bottom.
    cr.set_source_rgba(40 / 255.0, 20 / 255.0, 90 / 255.0, 150 / 255.0)
    y = size * 0.60
    for i in range(1, 7):
        cr.rectangle(0, y, size, i * 1.6)
        cr.fill()
        y += size * 0.045 + i * 1.6
    cr.set_source_rgba(24 / 255.0, 12 / 255.0, 60 / 255.0, 230 / 255.0)
    cr.rectangle(0, size * 0.80, size, size * 0.20)
    cr.fill()
    cr.set_source_rgba(1, 120 / 255.0, 200 / 255.0, 160 / 255.0)
    cr.set_line_width(2)
    for i in range(-6, 7):
        cr.move_to(size / 2.0 + i * 8, size * 0.80)
        cr.line_to(size / 2.0 + i * 60, size)
    for i in range(4):
        y = size * 0.80 + math.pow(i + 1, 1.6) * 6
        cr.move_to(0, y)
        cr.line_to(size, y)
    cr.stroke()
    out = io.BytesIO()
    surface.write_to_png(out)
    return out.getvalue()
