#!/usr/bin/env python3
"""Bakes the bottom-screen UI kit of the 3DS port (v1.1) into 3ds/uikit/*.png.
Needs Pillow; run by hand when the look changes (the PNGs are committed, the build only packs them).
usage: make_3ds_uikit.py <data dir> <out dir>"""
import math, os, sys
from PIL import Image, ImageDraw, ImageFont, ImageFilter

DATA, OUT = sys.argv[1:3]
THEME = "E"
K = 4                                   # supersampling
W, H = 320, 240
FB = "/usr/share/fonts/gsfonts/NimbusSans-Bold.otf"
FR = "/usr/share/fonts/gsfonts/NimbusSans-Regular.otf"
INK, SOFT, WHITE = (36, 52, 79), (98, 116, 142), (255, 255, 255)
ORANGE, GREEN, RED, NAVY, GOLD = (224, 127, 8), (60, 220, 120), (204, 64, 56), (22, 58, 138), (240, 172, 40)
LOOK_BUTTON = ([(0, 0xFFFFFF), (.45, 0xF3F6F8), (.78, 0xDFE5E9), (.92, 0xCBD3D9), (1, 0xAFB9C1)], 0x8E979F, 0x5F6870)
LOOK_PRIMARY = ([(0, 0xE98650), (.4, 0xD4663A), (.75, 0xC4552A), (.92, 0xB0461E), (1, 0x953812)], 0xA04A1C, 0x7A330C)
LOOK_RECESS = ([(0, 0x9FC4EE), (.06, 0xB4D4F4), (.5, 0xB4D4F4), (.9, 0xB4D4F4), (1, 0xC0DCF8)], 0x6F9BD0, 0x86AEDD)

def rgb(h): return ((h >> 16) & 255, (h >> 8) & 255, h & 255)
def mix(a, b, t):
    t = max(0, min(1, t)); return tuple(round(a[i] + (b[i] - a[i]) * t) for i in range(3))

def sprite(name, n=1, i=0):
    im = Image.open(f"{DATA}/gfx/{name}.bmp").convert("RGBA")
    key = im.getpixel((0, 0)); px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            if px[x, y] == key: px[x, y] = (0, 0, 0, 0)
    fh = im.height // n
    im = im.crop((0, i * fh, im.width, (i + 1) * fh))
    return im.crop(im.getbbox())

class Scr:
    def __init__(s):
        s.im = Image.new("RGBA", (W * K, H * K)); s.d = ImageDraw.Draw(s.im)
        tile = Image.open(f"{DATA}/gfx/191.bmp").convert("RGBA").resize((40 * K, 40 * K), Image.LANCZOS)
        for y in range(0, H * K, 40 * K):
            for x in range(0, W * K, 40 * K): s.im.paste(tile, (x, y))
        g = Image.new("RGBA", (1, H * K))
        for y in range(H * K):
            t = y / (H * K); g.putpixel((0, y), mix((255, 255, 255), (10, 40, 110), t) + (round(40 + 50 * t),))
        s.im.alpha_composite(g.resize((W * K, H * K)))
    def over(s, layer): s.im.alpha_composite(layer); s.d = ImageDraw.Draw(s.im)
    def rr(s, x, y, w, h, r, fill): s.d.rounded_rectangle([x * K, y * K, (x + w) * K - 1, (y + h) * K - 1], r * K, fill=fill)
    def shadow(s, x, y, w, h, r=10):
        l = Image.new("RGBA", s.im.size); ImageDraw.Draw(l).rounded_rectangle(
            [(x - 1) * K, (y + 2) * K, (x + w + 1) * K, (y + h + 4) * K], (r + 2) * K, fill=(16, 32, 70, 120))
        s.over(l.filter(ImageFilter.GaussianBlur(2.2 * K)))
    def skin(s, x, y, w, h, look=LOOK_BUTTON, r=10, hi=.85, dark=0):
        stops, e0, e1 = look
        l = Image.new("RGBA", s.im.size); d = ImageDraw.Draw(l)
        m = Image.new("L", s.im.size, 0)
        ImageDraw.Draw(m).rounded_rectangle([x * K, y * K, (x + w) * K - 1, (y + h) * K - 1], r * K, fill=255)
        for yy in range(int(h * K)):
            t = yy / (h * K)
            d.line([(x * K, y * K + yy), ((x + w) * K, y * K + yy)], fill=mix(rgb(e0), rgb(e1), (t - .6) / .3) + (255,))
        inner = Image.new("RGBA", s.im.size); di = ImageDraw.Draw(inner)
        ih = (h - 2.5) * K
        for yy in range(int(ih)):
            t = yy / ih; i = 0
            while i < 3 and t > stops[i + 1][0]: i += 1
            c = mix(rgb(stops[i][1]), rgb(stops[i + 1][1]), (t - stops[i][0]) / (stops[i + 1][0] - stops[i][0]))
            if yy < K and hi: c = mix(c, WHITE, hi)
            c = mix(c, (0, 0, 0), dark)
            di.line([(x * K, (y + 1) * K + yy), ((x + w) * K, (y + 1) * K + yy)], fill=c + (255,))
        mi = Image.new("L", s.im.size, 0)
        ImageDraw.Draw(mi).rounded_rectangle([(x + 1) * K, (y + 1) * K, (x + w - 1) * K - 1, (y + h - 1.5) * K - 1], (r - 1) * K, fill=255)
        l.paste(inner, (0, 0), mi); l.putalpha(m); s.over(l)
    def button(s, x, y, w, h, look=LOOK_BUTTON, focus=False, pressed=False, r=10):
        if not pressed: s.shadow(x, y, w, h, r)
        s.skin(x, y + (1 if pressed else 0), w, h, look, r, hi=0 if pressed else (.45 if look is LOOK_PRIMARY else .85), dark=.1 if pressed else 0)
        if focus: s.focus(x, y, w, h, r)
    def focus(s, x, y, w, h, r=10, off=4):
        l = Image.new("RGBA", s.im.size); d = ImageDraw.Draw(l)
        R = lambda o, **k: d.rounded_rectangle([(x - o) * K, (y - o) * K, (x + w + o) * K, (y + h + o) * K], (r + o) * K, **k)
        R(off + 3.2, outline=(255, 255, 255, 255), width=round(2 * K))      # white outer edge
        R(off + 1.2, outline=(46, 214, 112, 255), width=round(3.6 * K))      # green ring
        R(off - 1.0, outline=(255, 255, 255, 255), width=round(1.6 * K))     # white inner edge (separates it from orange/red/navy)
        s.over(l)
    def text(s, t, x, cy, px, col=INK, al="l", bold=True, shadow=False, maxw=None):
        f = ImageFont.truetype(FB if bold else FR, round(px * K * 0.74))
        w = s.d.textlength(t, font=f) / K
        if maxw and w > maxw and px * maxw / w >= 17:
            f = ImageFont.truetype(FB if bold else FR, round(px * K * 0.74 * maxw / w)); w = maxw
        x0 = x - (w / 2 if al == "c" else w if al == "r" else 0)
        if shadow: s.d.text((x0 * K, (cy + 1) * K), t, font=f, fill=(8, 30, 80, 170), anchor="lm")
        s.d.text((x0 * K, cy * K), t, font=f, fill=col, anchor="lm")
        return w
    def tag(s, t, cx, cy, w, col=NAVY):
        s.rr(cx - w / 2, cy - 10, w, 20, 5, col); s.text(t, cx, cy, 17, WHITE, "c", maxw=w - 8)
    def tab(s, t, right=False, glyph=None, focus=False, icon=None):
        w, h, x = 120, 36, (W - 120 if right else 0)
        y = H - 36 - (3 if focus else 0)
        top, bot = ((233, 140, 60), (176, 80, 20)) if focus else ((138, 138, 138), (100, 100, 100))
        edge = (255, 206, 120, 255) if focus else (196, 196, 196, 255)
        hh = H - y + 60
        l = Image.new("RGBA", s.im.size); d = ImageDraw.Draw(l)
        def shape(o, r, fill):
            x0, x1 = ((x + o, W + 60) if right else (-60, x + w - o))
            d.rounded_rectangle([x0 * K, (y + o) * K, x1 * K, (H + 60) * K], r * K, fill=fill)
        shape(0, 24, (0, 0, 0, 46)); shape(2, 22, edge)
        s.over(l)
        l = Image.new("RGBA", s.im.size); d = ImageDraw.Draw(l)
        m = Image.new("L", s.im.size, 0); dm = ImageDraw.Draw(m)
        x0, x1 = ((x + 4, W + 60) if right else (-60, x + w - 4))
        dm.rounded_rectangle([x0 * K, (y + 4) * K, x1 * K, (H + 60) * K], 20 * K, fill=255)
        for yy in range((H - y) * K):
            d.line([(x * K, y * K + yy), ((x + w) * K, y * K + yy)], fill=mix(top, bot, yy / ((H - y) * K)) + (255,))
        l.putalpha(m); s.over(l)
        cx = x + w / 2 + (4 if right else -4)
        cy = y + 21
        px = 21
        if glyph == "START":
            tw = s.text(t, 0, -99, px); pw = 52; gx = cx - (tw + pw + 5) / 2
            s.rr(gx, cy - 10, pw, 20, 10, WHITE); s.text("START", gx + pw / 2, cy + .5, 17, (90, 90, 90), "c"); s.text(t, gx + pw + 5, cy, px, WHITE)
        elif glyph:
            tw = s.text(t, 0, -99, px); gx = cx - (tw + 24) / 2
            s.glyph(glyph, gx + 10, cy, 9.5); s.text(t, gx + 24, cy, px, WHITE)
        elif icon:
            tw = s.text(t, 0, -99, px); gx = cx - (tw + 26) / 2
            s.icon(icon, gx + 11, cy, WHITE); s.text(t, gx + 26, cy, px, WHITE)
        else: s.text(t, cx, cy, px, WHITE, "c")
    def glyph(s, ch, cx, cy, r=8.5, fg=WHITE, ink=(90, 90, 90)):
        s.d.ellipse([(cx - r) * K, (cy - r) * K, (cx + r) * K, (cy + r) * K], fill=fg)
        s.text(ch, cx, cy + .5, r * 1.9, ink, "c")
    def dots(s, x, y, w, col=(154, 162, 171)):
        for i in range(0, int(w) + 1, 8): s.d.ellipse([(x + i) * K, y * K, (x + i + 2.8) * K, (y + 2.8) * K], fill=col)
    def spr(s, im, cx, cy, width=None, alpha=1.0):
        if width: im = im.resize((round(width * K), round(im.height * width / im.width * K)), Image.LANCZOS)
        else: im = im.resize((im.width * K, im.height * K), Image.NEAREST)
        if alpha < 1: im.putalpha(im.getchannel("A").point(lambda a: int(a * alpha)))
        s.im.alpha_composite(im, (round(cx * K - im.width / 2), round(cy * K - im.height / 2))); s.d = ImageDraw.Draw(s.im)
    def arrow(s, cx, cy, right, col=ORANGE):
        d = 1 if right else -1
        s.d.line([((cx - 3 * d) * K, (cy - 6) * K), ((cx + 3 * d) * K, cy * K), ((cx - 3 * d) * K, (cy + 6) * K)], fill=col, width=round(2.4 * K), joint="curve")
    def icon(s, kind, cx, cy, col=ORANGE):
        d, k, w = s.d, K, 2 * K
        P = lambda *pts: [((cx + x) * k, (cy + y) * k) for x, y in pts]
        if kind == "trophy":
            d.arc(P((-6, -14), (6, 2)), 0, 180, fill=col, width=w); d.line(P((-6, -8), (-6, -6)), fill=col, width=w)
            d.line(P((-6, -8), (6, -8)), fill=col, width=w); d.line(P((6, -8), (6, -6)), fill=col, width=w)
            d.line(P((0, 2), (0, 6)), fill=col, width=w); d.line(P((-5, 7), (5, 7)), fill=col, width=w)
            d.arc(P((-10, -8), (-4, -1)), 90, 270, fill=col, width=w); d.arc(P((4, -8), (10, -1)), 270, 90, fill=col, width=w)
        elif kind == "sliders":
            for i, (yy, kx) in enumerate(((-6, 3), (0, -4), (6, 1))):
                d.line(P((-9, yy), (9, yy)), fill=col, width=w)
                d.ellipse(P((kx - 3, yy - 3), (kx + 3, yy + 3)), fill=WHITE, outline=col, width=w)
        elif kind == "pause":
            d.rounded_rectangle(P((-6, -7), (-2, 7)), k, fill=col); d.rounded_rectangle(P((2, -7), (6, 7)), k, fill=col)
        elif kind == "keyboard":
            d.rounded_rectangle(P((-11, -7), (11, 7)), 2 * k, outline=col, width=w)
            for x in (-6, -2, 2, 6): d.point(P((x, -2)), fill=col); d.ellipse(P((x - 1, -3), (x + 1, -1)), fill=col)
            d.line(P((-5, 3), (5, 3)), fill=col, width=w)
        elif kind == "home":
            d.polygon(P((0, -9), (10, 0), (-10, 0)), fill=col); d.rectangle(P((-7, 0), (7, 8)), fill=col)
            d.rectangle(P((-2, 3), (2, 8)), fill=WHITE)
        elif kind == "check":
            d.line(P((-7, 0), (-2, 5), (7, -6)), fill=col, width=round(2.6 * k), joint="curve")
        elif kind == "play":
            d.polygon(P((-5, -8), (8, 0), (-5, 8)), fill=col)
    def done(s): return s.im.resize((W * 2, H * 2), Image.LANCZOS).convert("RGB")

HURT = sprite("211")
PET, PETFLY, POTION = sprite("187"), sprite("154"), sprite("134")
HEART = sprite("150", 4, 0)
EPIWORD = sprite("192")                                        # game lettering "EPISODE"
DIG = {c: Image.open(f"{DATA}/gfx/108.bmp") for c in ""}        # placeholder, filled below
def _digits():
    im = Image.open(f"{DATA}/gfx/108.bmp").convert("RGBA"); key = im.getpixel((0, 0)); px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            if px[x, y] == key: px[x, y] = (0, 0, 0, 0)
    return {c: im.crop((0, i * 22, 14, (i + 1) * 22)) for i, c in enumerate("0123456789-")}
DIG = _digits()
def digits(s, t, x, cy, f=1, al="l"):
    """the game's own bitmap numerals (108), integer-scaled, nearest."""
    adv = 13 * f; w = adv * len(t) + f
    x0 = x - (w / 2 if al == "c" else w if al == "r" else 0)
    for i, ch in enumerate(t):
        g = DIG[ch].resize((14 * f * K, 22 * f * K), Image.NEAREST)
        s.im.alpha_composite(g, (round((x0 + i * adv) * K), round((cy - 11 * f) * K)))
    s.d = ImageDraw.Draw(s.im); return w
def logo():
    c = Image.new("RGBA", (600, 226))
    for n, cx in (("197", 100), ("196", 500)):
        im = Image.open(f"{DATA}/gfx/{n}.bmp").convert("RGBA"); key = im.getpixel((0, 0))
        im.putdata([(0, 0, 0, 0) if p == key else p for p in im.getdata()]); c.alpha_composite(im, (cx - im.width // 2, 113 - im.height // 2))
    im = Image.open(f"{DATA}/gfx/195.bmp").convert("RGBA"); key = im.getpixel((0, 0))
    im.putdata([(0, 0, 0, 0) if p == key else p for p in im.getdata()]); c.alpha_composite(im, (300 - im.width // 2, 133 - im.height // 2))
    return c
LOGO = logo()


# ================= Options E / F: white cards, one selector =================
# E: white + orange only.  F: white + small colour details (never a fully coloured card, except
# deliberate ones: red "Tap again to quit").  Selection = orange (ring on cards/rows, fill on buttons).
E = THEME == "E"
DANGER = (204, 64, 56)
LOOK_DANGER = ([(0, 0xE86A60), (.5, 0xD0453C), (.92, 0xA02A22), (1, 0x8A2018)], 0x8A2018, 0x6A1810)
LOOK_BLUE = ([(0, 0x6FA4EE), (.4, 0x4A86DC), (.75, 0x3A74CC), (.92, 0x2F64B8), (1, 0x2452A0)], 0x2452A0, 0x1A3F80)
LOOK_FIELD = ([(0, 0xD9DEE4), (.08, 0xEEF1F4), (.5, 0xF4F6F8), (.9, 0xF4F6F8), (1, 0xFFFFFF)], 0xB5BDC6, 0xC6CDD5)
DEEP = (176, 80, 20)
BLUE, LEAF, GOLDC, PINK = (58, 123, 213), (40, 168, 96), (214, 150, 20), (226, 60, 120)
EPI = (ORANGE, PINK, LEAF)
T = dict(
    trophy=ORANGE if E else GOLDC, sliders=ORANGE if E else BLUE, home=ORANGE if E else DANGER, check=ORANGE if E else LEAF,
    seg=LOOK_PRIMARY if E else LOOK_BLUE, music=ORANGE if E else BLUE, sound=ORANGE if E else LEAF,
    power=((236, 140, 30), (200, 104, 8)) if E else ((255, 206, 70), (214, 150, 20)),
    heart=((255, 132, 84), (222, 62, 40), (150, 36, 20)) if E else ((255, 128, 176), (226, 60, 120), (150, 24, 80)),
)

def header(s, t, danger=False):
    f = ImageFont.truetype(FB, round(19 * K * 0.74)); w = max(110, s.d.textlength(t, font=f) / K + 30)
    if E:
        c = DANGER if danger else ORANGE
        s.rr(160 - w / 2, 6, w, 24, 12, c); s.rr(160 - w / 2 + 2, 8, w - 4, 20, 10, WHITE)
        s.text(t, 160, 18, 19, DANGER if danger else DEEP, "c")
    else:
        s.rr(160 - w / 2, 6, w, 24, 12, WHITE); s.rr(160 - w / 2 + 1.5, 7.5, w - 3, 21, 10.5, DANGER if danger else NAVY)
        s.text(t, 160, 18, 19, WHITE, "c")

def ring(s, x, y, w, h, r=10, off=3):
    """the one selector: a single orange ring"""
    l = Image.new("RGBA", s.im.size); d = ImageDraw.Draw(l)
    d.rounded_rectangle([(x - off - 3.4) * K, (y - off - 3.4) * K, (x + w + off + 3.4) * K, (y + h + off + 3.4) * K], (r + off + 3.4) * K,
                        outline=ORANGE + (255,), width=round(3.4 * K))
    s.over(l)

def btn(s, x, y, w, h, sel=False, pressed=False, r=11, look=None):
    """white button; orange when selected; sinks 2 px and darkens when pressed"""
    look = look or (LOOK_PRIMARY if sel else LOOK_BUTTON)
    if pressed:
        s.rr(x, y + 1, w, h + 1, r, (20, 40, 90, 70)); s.skin(x, y + 2, w, h, look, r, hi=0, dark=.15)
        l = Image.new("RGBA", s.im.size); d = ImageDraw.Draw(l)                 # inner top shade
        d.rounded_rectangle([(x + 1) * K, (y + 3) * K, (x + w - 1) * K, (y + h) * K], (r - 1) * K, outline=(0, 0, 0, 46), width=round(1.6 * K))
        s.over(l); return 2
    s.shadow(x, y, w, h, r); s.skin(x, y, w, h, look, r, hi=.45 if look is not LOOK_BUTTON else .85); return 0

def _grad(size, top, bot):
    g = Image.new("RGBA", (1, size))
    for y in range(size): g.putpixel((0, y), mix(top, bot, y / size) + (255,))
    return g.resize((size, size))

def heart(size, full=True):
    """high-resolution heart (vector), replaces the 16 px bitmap"""
    S = size * K; im = Image.new("RGBA", (S, S))
    def mask(inset):
        m = Image.new("L", (S, S), 0); d = ImageDraw.Draw(m); r = .262 * S - inset
        for cx in (.275, .725): d.ellipse([cx * S - r, .33 * S - r, cx * S + r, .33 * S + r], fill=255)
        i = inset * 1.35
        d.polygon([(.055 * S + i, .455 * S), (.5 * S, .955 * S - i * 1.2), (.945 * S - i, .455 * S), (.82 * S, .25 * S), (.5 * S, .33 * S), (.18 * S, .25 * S)], fill=255)
        return m.filter(ImageFilter.GaussianBlur(K * .35))
    top, bot, edge = T["heart"] if full else ((236, 239, 243), (216, 221, 227), (176, 184, 194))
    im.paste(Image.new("RGBA", (S, S), edge + (255,)), (0, 0), mask(0))
    im.paste(_grad(S, top, bot), (0, 0), mask(size * K * .055))
    if full:
        hl = Image.new("RGBA", (S, S)); ImageDraw.Draw(hl).ellipse([.17 * S, .17 * S, .37 * S, .33 * S], fill=(255, 255, 255, 170))
        im.alpha_composite(hl.filter(ImageFilter.GaussianBlur(K * .6)))
    return im

def potion(size):
    """the game's potion (bitmap 134, 19x23) retraced in high resolution: same jug, cap and handle"""
    S = size * K; u = S / 23; ox = (S - 19 * u) / 2
    im = Image.new("RGBA", (S, S)); d = ImageDraw.Draw(im)
    B = lambda *v: [ox + v[i] * u if i % 2 == 0 else v[i] * u for i in range(len(v))]
    Pt = lambda *pts: [(ox + x * u, y * u) for x, y in pts]
    edge, glass, glass2 = (30, 28, 64), (206, 232, 252), (150, 196, 236)
    d.ellipse(B(9.6, 5.2, 18.4, 14), outline=edge, width=round(3.1 * u))                      # handle
    d.ellipse(B(10.6, 6.2, 17.4, 13), outline=glass2, width=round(1.1 * u))
    d.rounded_rectangle(B(4.6, 20, 12.4, 22.6), 1 * u, fill=edge)                             # foot
    d.ellipse(B(.6, 9.6, 16.4, 22.2), fill=edge)                                              # body
    d.polygon(Pt((6, 2.5), (11, 2.5), (11.1, 9), (13.4, 13.5), (3.6, 13.5), (5.9, 9)), fill=edge)   # neck
    body = B(1.7, 10.7, 15.3, 21.1)
    d.ellipse(body, fill=glass)
    d.polygon(Pt((7.1, 3), (9.9, 3), (10, 9.3), (12, 13.6), (5, 13.6), (7, 9.3)), fill=glass)
    m = Image.new("L", (S, S), 0); dm = ImageDraw.Draw(m); dm.ellipse(body, fill=255); dm.rectangle([0, 0, S, 14.6 * u], fill=0)
    g = Image.new("RGBA", (1, S))
    for y in range(S): g.putpixel((0, y), mix((236, 84, 108), (150, 30, 84), (y / u - 14.6) / 6.5) + (255,))
    im.paste(g.resize((S, S)), (0, 0), m); d = ImageDraw.Draw(im)
    d.ellipse(B(3.4, 13.2, 7.6, 16.4), fill=(255, 255, 255))                                  # shine, as in the sprite
    d.rounded_rectangle(B(7.7, 4, 8.5, 11), .4 * u, fill=(255, 255, 255))
    d.rounded_rectangle(B(5.2, .3, 11.8, 3.5), 1 * u, fill=edge)                              # red cap
    d.rounded_rectangle(B(6.1, 1, 10.9, 2.8), .6 * u, fill=(214, 48, 44)); d.rectangle(B(7.9, 1, 9.1, 2.8), fill=(255, 236, 230))
    return im
def put(s, im, cx, cy):
    s.im.alpha_composite(im, (round(cx * K - im.width / 2), round(cy * K - im.height / 2))); s.d = ImageDraw.Draw(s.im)


# ================= bake =================
class El(Scr):
    """transparent canvas; elements are drawn with a margin and cut out at 1x"""
    def __init__(s):
        s.im = Image.new("RGBA", (W * K, H * K)); s.d = ImageDraw.Draw(s.im)
    def cut(s, x, y, w, h):
        return s.im.crop((x * K, y * K, (x + w) * K, (y + h) * K)).resize((w, h), Image.LANCZOS)

def bleed(im):
    """colour under transparent pixels = nearby opaque colour (no dark fringe when filtered)"""
    a = im.getchannel("A")
    pm = Image.composite(im, Image.new("RGBA", im.size), a).convert("RGB")
    out = im.copy()
    for rad in (1, 2, 4):
        b = pm.filter(ImageFilter.GaussianBlur(rad)); ba = a.filter(ImageFilter.GaussianBlur(rad))
        bp, ap, op, sp = b.load(), ba.load(), out.load(), a.load()
        for y in range(im.height):
            for x in range(im.width):
                if sp[x, y] == 0 and op[x, y][:3] == (0, 0, 0) and ap[x, y] > 0:
                    k = 255 / ap[x, y]; op[x, y] = tuple(min(255, round(c * k)) for c in bp[x, y]) + (0,)
    return out

OUTS = {}
def el(name, draw, x, y, w, h):
    s = El(); draw(s); OUTS[name] = s.cut(x, y, w, h)

X, Y = 40, 40
for nm, look, hi in (("skin_white", LOOK_BUTTON, .85), ("skin_orange", LOOK_PRIMARY, .45), ("skin_red", LOOK_DANGER, .45)):
    el(nm, lambda s: s.skin(X, Y, 26, 44, look, 11, hi=hi), X, Y, 26, 44)
el("skin_field", lambda s: s.skin(X, Y, 26, 44, LOOK_FIELD, 10, hi=0), X, Y, 26, 44)
el("shadow", lambda s: s.shadow(X, Y, 26, 44, 11), X - 7, Y - 5, 40, 58)
el("ring", lambda s: ring(s, X, Y, 26, 26, 12), X - 7, Y - 7, 40, 40)
def _hdr(s, danger):
    c = DANGER if danger else ORANGE
    s.rr(X, Y, 26, 24, 12, c); s.rr(X + 2, Y + 2, 22, 20, 10, WHITE)
el("header", lambda s: _hdr(s, False), X, Y, 26, 24)
el("header_red", lambda s: _hdr(s, True), X, Y, 26, 24)
el("tab_l", lambda s: s.tab(""), 0, 200, 124, 40)
el("tab_r", lambda s: s.tab("", right=True), 196, 200, 124, 40)
el("disc", lambda s: s.d.ellipse([X * K, Y * K, (X + 19) * K, (Y + 19) * K], fill=WHITE), X, Y, 19, 19)
el("startpill", lambda s: s.rr(X, Y, 52, 20, 10, WHITE), X, Y, 52, 20)
el("seg_on", lambda s: s.skin(X, Y, 28, 26, LOOK_PRIMARY, 13, hi=.4), X, Y, 28, 26)
el("seg_track", lambda s: s.skin(X, Y, 32, 30, LOOK_FIELD, 15, hi=0), X, Y, 32, 30)
def _trk(s): s.rr(X, Y, 12, 10, 5, (176, 184, 194)); s.rr(X + 1, Y + 1, 10, 8, 4, (226, 230, 235))
def _fil(s): s.rr(X, Y, 12, 10, 5, mix(ORANGE, (0, 0, 0), .25)); s.rr(X + 1, Y + 1, 10, 7, 3.5, ORANGE)
el("slider_track", _trk, X, Y, 12, 10); el("slider_fill", _fil, X, Y, 12, 10)
def _knob(s):
    kx, cy = X + 12, Y + 12
    l = Image.new("RGBA", s.im.size); ImageDraw.Draw(l).ellipse([(kx - 10) * K, (cy - 8) * K, (kx + 10) * K, (cy + 12) * K], fill=(16, 32, 70, 110)); s.over(l.filter(ImageFilter.GaussianBlur(1.6 * K)))
    s.d.ellipse([(kx - 10) * K, (cy - 10) * K, (kx + 10) * K, (cy + 10) * K], fill=(142, 151, 159))
    s.d.ellipse([(kx - 9) * K, (cy - 9) * K, (kx + 9) * K, (cy + 8.4) * K], fill=WHITE)
    s.d.ellipse([(kx - 3.5) * K, (cy - 3.5) * K, (kx + 3.5) * K, (cy + 3.5) * K], fill=ORANGE)
el("knob", _knob, X - 2, Y - 2, 28, 30)
hi_, lo_ = T["power"]
def _slot(s): s.rr(X, Y, 14, 22, 6, (196, 203, 211)); s.rr(X, Y + 1.5, 14, 20.5, 6, (224, 229, 234))
def _pfill(s): s.rr(X, Y, 14, 22, 6, lo_); s.rr(X, Y, 14, 19, 6, hi_); s.rr(X + 3, Y + 2, 8, 4, 2, (255, 255, 255, 120))
el("pw_slot", _slot, X, Y, 14, 22); el("pw_fill", _pfill, X, Y, 14, 22)
def _low(s): s.rr(X, Y, 24, 24, 9, DANGER); s.rr(X + 2, Y + 2, 20, 20, 7, (255, 226, 222))
el("low_band", _low, X, Y, 24, 24)
el("pill_red", lambda s: s.rr(X, Y, 24, 22, 11, DANGER), X, Y, 24, 22)
el("dot", lambda s: s.d.ellipse([X * K, Y * K, (X + 2.8) * K, (Y + 2.8) * K], fill=(154, 162, 171)), X, Y, 3, 3)
el("heart", lambda s: put(s, heart(36, True), X + 18, Y + 18), X, Y, 36, 36)
el("heart_empty", lambda s: put(s, heart(36, False), X + 18, Y + 18), X, Y, 36, 36)
el("potion_l", lambda s: put(s, potion(46), X + 23, Y + 23), X, Y, 46, 46)
el("potion_s", lambda s: put(s, potion(26), X + 13, Y + 13), X, Y, 26, 26)
for ic in ("trophy", "sliders", "home", "play", "keyboard", "check"):
    el("ic_" + ic, lambda s: s.icon(ic, X + 13, Y + 14, ORANGE), X, Y, 26, 26)
    el("ic_" + ic + "_w", lambda s: s.icon(ic, X + 13, Y + 14, WHITE), X, Y, 26, 26)
# episode thumbnails with the enemy that is most common in (and, for 2 and 3, exclusive to) that episode
for i, (bg, foe) in enumerate((("110", "118"), ("127", "141"), ("133", "257"))):
    def _th(s):
        th = Image.open(f"{DATA}/gfx/{bg}.bmp").convert("RGBA").crop((110, 90, 510, 390)).resize((78 * K, 58 * K), Image.LANCZOS)
        m = Image.new("L", th.size, 0); ImageDraw.Draw(m).rounded_rectangle([0, 0, th.width - 1, th.height - 1], 7 * K, fill=255)
        s.rr(X, Y, 80, 60, 8, (150, 158, 168)); s.im.paste(th, ((X + 1) * K, (Y + 1) * K), m)
        fs = sprite(foe, 2, 0); f = 30 / max(fs.size); fs = fs.resize((round(fs.width * f), round(fs.height * f)), Image.LANCZOS)
        s.spr(fs, X + 67, Y + 47)
    el(f"thumb{i + 1}", _th, X, Y, 84, 64)

os.makedirs(OUT, exist_ok=True)
for n, im in OUTS.items(): bleed(im).save(f"{OUT}/{n}.png")
print(len(OUTS), "images")
