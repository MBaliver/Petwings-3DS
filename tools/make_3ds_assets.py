#!/usr/bin/env python3
"""Graphics for the Nintendo 3DS build, made from the game's own bitmaps.

Usage:
  make_3ds_assets.py ui   <data dir> <out dir>   sprites for the bottom-screen UI + ui.t3s (tex3ds)
  make_3ds_assets.py meta <data dir> <meta dir>  HOME Menu icon (48x48), banner (256x128) and jingle

`ui` only needs the Python standard library and runs on every build. `meta` also needs
rsvg-convert, ImageMagick (`magick`) and ffmpeg; its output (3ds/meta/icon.png, banner.png,
banner.wav) is committed.
"""
import base64
import math
import os
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from prepare_data import png_rgba, read_bmp8  # noqa: E402


# ------------------------------------------------------------------ RGBA helpers
def sprite(gfx, name):
    """(w, h, rgba) of a game bitmap; its top-left colour is the transparent one."""
    w, h, pal, px = read_bmp8(os.path.join(gfx, name + ".bmp"))
    t = px[0][0]
    out = bytearray(w * h * 4)
    for y in range(h):
        for x in range(w):
            c = px[y][x]
            if c != t:
                out[(y * w + x) * 4:(y * w + x) * 4 + 4] = bytes(pal[c]) + b"\xff"
    return w, h, out


def compose(gfx, parts, W, H):
    """Sprites blitted at their centres: parts = [(name, cx, cy), ...]."""
    out = bytearray(W * H * 4)
    for name, cx, cy in parts:
        w, h, src = sprite(gfx, name)
        x0, y0 = cx - w // 2, cy - h // 2
        for y in range(h):
            for x in range(w):
                i = (y * w + x) * 4
                if src[i + 3] and 0 <= x0 + x < W and 0 <= y0 + y < H:
                    j = ((y0 + y) * W + x0 + x) * 4
                    out[j:j + 4] = src[i:i + 4]
    return W, H, out


def crop(img):
    """Trim fully transparent borders."""
    w, h, px = img
    xs = [x for y in range(h) for x in range(w) if px[(y * w + x) * 4 + 3]]
    ys = [y for y in range(h) for x in range(w) if px[(y * w + x) * 4 + 3]]
    x0, x1, y0, y1 = min(xs), max(xs) + 1, min(ys), max(ys) + 1
    out = bytearray()
    for y in range(y0, y1):
        out += px[(y * w + x0) * 4:(y * w + x1) * 4]
    return x1 - x0, y1 - y0, out


def resize(img, W, H):
    """Area-averaged down-scale with premultiplied alpha (no dark fringes)."""
    w, h, px = img
    out = bytearray(W * H * 4)
    for Y in range(H):
        sy0, sy1 = Y * h / H, (Y + 1) * h / H
        for X in range(W):
            sx0, sx1 = X * w / W, (X + 1) * w / W
            r = g = b = a = n = 0.0
            yy = int(sy0)
            while yy < sy1:
                wy = min(sy1, yy + 1) - max(sy0, yy)
                xx = int(sx0)
                while xx < sx1:
                    wt = wy * (min(sx1, xx + 1) - max(sx0, xx))
                    i = (yy * w + xx) * 4
                    al = px[i + 3] / 255.0 * wt
                    r += px[i] * al; g += px[i + 1] * al; b += px[i + 2] * al
                    a += al; n += wt
                    xx += 1
                yy += 1
            j = (Y * W + X) * 4
            if a > 0:
                out[j:j + 4] = bytes((round(r / a), round(g / a), round(b / a), round(255 * a / n)))
    return W, H, out


def frame(img, i, n):
    """Frame i of n stacked vertically."""
    w, h, px = img
    fh = h // n
    return w, fh, px[i * fh * w * 4:(i + 1) * fh * w * 4]


def scaled(img, width):
    w, h, _ = img
    return resize(img, width, max(1, round(h * width / w)))


def bleed(img, passes=4):
    """Give fully transparent pixels the colour of their opaque neighbours. Bilinear filtering on
    the GPU mixes in the colour of transparent texels too; black ones leave dark fringes."""
    w, h, px = img
    px = bytearray(px)
    known = [px[i * 4 + 3] > 0 for i in range(w * h)]
    for _ in range(passes):
        new_known = known[:]
        for y in range(h):
            for x in range(w):
                i = y * w + x
                if known[i]:
                    continue
                r = g = b = n = 0
                for dy in (-1, 0, 1):
                    for dx in (-1, 0, 1):
                        xx, yy = x + dx, y + dy
                        if 0 <= xx < w and 0 <= yy < h and known[yy * w + xx]:
                            j = (yy * w + xx) * 4
                            r += px[j]; g += px[j + 1]; b += px[j + 2]; n += 1
                if n:
                    px[i * 4:i * 4 + 3] = bytes((r // n, g // n, b // n))
                    new_known[i] = True
        known = new_known
    return w, h, px


def save(path, img):
    w, h, px = img
    with open(path, "wb") as f:
        f.write(png_rgba(w, h, px))


def logo(gfx):
    # same arrangement as the title screen: wings 400 px apart, logo 20 px lower
    return compose(gfx, [("197", 100, 113), ("196", 500, 113), ("195", 300, 133)], 600, 226)


# ------------------------------------------------------------------ bottom-screen UI atlas
def make_ui(data, out):
    gfx = os.path.join(data, "gfx")
    os.makedirs(out, exist_ok=True)
    images = {
        "logo": scaled(logo(gfx), 236),
        "petfly": scaled(crop(sprite(gfx, "154")), 92),
        "tile": sprite(gfx, "191"),
    }
    names = []
    for name, img in images.items():
        p = os.path.join(out, name + ".png")
        save(p, bleed(img))
        names.append(p)
    # v1.1 UI kit: baked by tools/make_3ds_uikit.py and committed (3ds/uikit)
    kit = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "3ds", "uikit")
    names += sorted(os.path.join(kit, f) for f in os.listdir(kit) if f.endswith(".png"))
    with open(os.path.join(out, "ui.t3s"), "w") as f:
        f.write("--atlas -f rgba8888 -z auto --border edge\n")
        for p in names:
            f.write(os.path.abspath(p) + "\n")


# ------------------------------------------------------------------ HOME Menu icon and banner
def data_uri(img):
    w, h, px = img
    return "data:image/png;base64," + base64.b64encode(png_rgba(w, h, px)).decode()


def render_svg(svg, w, h, path, supersample):
    with tempfile.TemporaryDirectory() as tmp:
        s, big = os.path.join(tmp, "in.svg"), os.path.join(tmp, "big.png")
        open(s, "w").write(svg)
        subprocess.run(["rsvg-convert", "-w", str(w * supersample), "-h", str(h * supersample),
                        "-o", big, s], check=True)
        subprocess.run(["magick", big, "-filter", "Box", "-resize", f"{w}x{h}!", path], check=True)


def make_meta(data, meta):
    gfx = os.path.join(data, "gfx")
    pet = crop(sprite(gfx, "154"))       # the flying pet (also the web app icon)
    tile = sprite(gfx, "191")            # blue checker tile from the title screen
    lg = crop(logo(gfx))

    # Icon: fully opaque (the HOME Menu has no icon transparency; transparent pixels show black).
    pw, ph, _ = pet
    s = 384
    k = s * 0.86 / max(pw, ph)
    icon = f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
  width="{s}" height="{s}" viewBox="0 0 {s} {s}">
  <defs>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#8fe1ff"/><stop offset="0.55" stop-color="#3fa6f2"/>
      <stop offset="1" stop-color="#1f62d6"/>
    </linearGradient>
    <radialGradient id="sun" cx="0.32" cy="0.26" r="0.7">
      <stop offset="0" stop-color="#ffffff" stop-opacity="0.75"/>
      <stop offset="0.45" stop-color="#ffffff" stop-opacity="0.12"/>
      <stop offset="1" stop-color="#ffffff" stop-opacity="0"/>
    </radialGradient>
    <filter id="sh" x="-20%" y="-20%" width="140%" height="140%">
      <feDropShadow dx="0" dy="10" stdDeviation="9" flood-color="#0b2f73" flood-opacity="0.45"/>
    </filter>
  </defs>
  <rect width="{s}" height="{s}" fill="url(#sky)"/>
  <rect width="{s}" height="{s}" fill="url(#sun)"/>
  <g fill="#ffffff" opacity="0.92">
    <circle cx="40" cy="352" r="60"/><circle cx="130" cy="372" r="58"/><circle cx="230" cy="380" r="62"/>
    <circle cx="330" cy="360" r="66"/><circle cx="380" cy="300" r="40"/>
  </g>
  <g fill="#ffffff" opacity="0.5">
    <circle cx="300" cy="70" r="26"/><circle cx="334" cy="64" r="32"/><circle cx="364" cy="78" r="22"/>
  </g>
  <image filter="url(#sh)" x="{(s - pw * k) / 2:.1f}" y="{(s - ph * k) / 2 - 6:.1f}"
    width="{pw * k:.1f}" height="{ph * k:.1f}" xlink:href="{data_uri(pet)}"
    style="image-rendering:optimizeQuality"/>
</svg>"""
    render_svg(icon, 48, 48, os.path.join(meta, "icon.png"), 8)

    # Banner: a rounded card that floats over the HOME Menu theme (transparent outside).
    W, H, ss = 256, 128, 4
    lw, lh, _ = lg
    lk = 196 / lw
    rw, rh, _ = pet
    rk = 66 / rh
    rays = "".join(
        f'<polygon points="128,54 {128 + 300 * math.cos(a):.0f},{54 + 300 * math.sin(a):.0f} '
        f'{128 + 300 * math.cos(a + 0.16):.0f},{54 + 300 * math.sin(a + 0.16):.0f}"/>'
        for a in (i * math.pi / 6 for i in range(12)))
    banner = f"""<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink"
  width="{W}" height="{H}" viewBox="0 0 {W} {H}">
  <defs>
    <linearGradient id="sky" x1="0" y1="0" x2="0" y2="1">
      <stop offset="0" stop-color="#9be6ff"/><stop offset="0.6" stop-color="#46a9f3"/>
      <stop offset="1" stop-color="#2468d8"/>
    </linearGradient>
    <pattern id="chk" width="40" height="40" patternUnits="userSpaceOnUse" patternTransform="rotate(-12)">
      <image width="40" height="40" xlink:href="{data_uri(tile)}"/>
    </pattern>
    <radialGradient id="glow" cx="0.5" cy="0.45" r="0.6">
      <stop offset="0" stop-color="#ffffff" stop-opacity="0.85"/>
      <stop offset="0.5" stop-color="#ffffff" stop-opacity="0.18"/>
      <stop offset="1" stop-color="#ffffff" stop-opacity="0"/>
    </radialGradient>
    <clipPath id="card"><rect x="6" y="6" width="244" height="112" rx="16"/></clipPath>
    <filter id="sh" x="-10%" y="-10%" width="120%" height="130%">
      <feDropShadow dx="0" dy="2" stdDeviation="2" flood-color="#0b2f73" flood-opacity="0.5"/>
    </filter>
  </defs>
  <rect x="6" y="8" width="244" height="112" rx="16" fill="#000" opacity="0.28"/>
  <g clip-path="url(#card)">
    <rect width="{W}" height="{H}" fill="url(#sky)"/>
    <rect x="-40" y="-40" width="340" height="210" fill="url(#chk)" opacity="0.32"/>
    <g fill="#ffffff" opacity="0.16">
      {rays}
    </g>
    <rect width="{W}" height="{H}" fill="url(#glow)"/>
    <g fill="#ffffff">
      <circle cx="10" cy="124" r="22"/><circle cx="44" cy="132" r="22"/><circle cx="84" cy="136" r="20"/>
      <circle cx="170" cy="138" r="18"/><circle cx="214" cy="130" r="22"/><circle cx="250" cy="120" r="22"/>
    </g>
    <g stroke="#ffffff" stroke-linecap="round" opacity="0.8">
      <line x1="150" y1="98" x2="180" y2="94" stroke-width="2.5"/>
      <line x1="146" y1="108" x2="170" y2="105" stroke-width="2"/>
      <line x1="156" y1="88" x2="176" y2="85" stroke-width="1.5"/>
    </g>
    <g fill="#fff6b0">
      <path d="M28 26 l2.5 6 6 2.5 -6 2.5 -2.5 6 -2.5 -6 -6 -2.5 6 -2.5z"/>
      <path d="M222 22 l2 5 5 2 -5 2 -2 5 -2 -5 -5 -2 5 -2z"/>
      <path d="M40 90 l1.5 3.5 3.5 1.5 -3.5 1.5 -1.5 3.5 -1.5 -3.5 -3.5 -1.5 3.5 -1.5z"/>
    </g>
    <image filter="url(#sh)" transform="rotate(-6 128 50)" x="{128 - lw * lk / 2:.1f}" y="{50 - lh * lk / 2:.1f}"
      width="{lw * lk:.1f}" height="{lh * lk:.1f}" xlink:href="{data_uri(lg)}"/>
    <image filter="url(#sh)" transform="rotate(-10 212 92)" x="{212 - rw * rk / 2:.1f}" y="{92 - rh * rk / 2:.1f}"
      width="{rw * rk:.1f}" height="{rh * rk:.1f}" xlink:href="{data_uri(pet)}"/>
  </g>
  <rect x="7" y="7" width="242" height="110" rx="15" fill="none" stroke="#ffffff" stroke-width="2" opacity="0.9"/>
</svg>"""
    out = os.path.join(meta, "banner.png")
    render_svg(banner, W, H, out, ss)
    # the HOME Menu stores banners as RGBA4444: dither to those 16 levels instead of banding
    subprocess.run(["magick", out, "-channel", "RGBA", "-ordered-dither", "o4x4,16", out], check=True)

    # banner jingle: the opening of the title music (HOME Menu banner sounds last up to 3 s)
    music = os.path.join(data, "music", "music03.ogg")
    if os.path.exists(music):
        subprocess.run(["ffmpeg", "-loglevel", "error", "-y", "-i", music, "-t", "2.9",
                        # louder: the HOME Menu plays banners quietly; loudness-normalised with a true-peak ceiling
                        "-af", "loudnorm=I=-14:TP=-1:LRA=11,afade=t=in:d=0.05,afade=t=out:st=2.2:d=0.7",
                        "-ac", "2", "-ar", "32000", "-c:a", "pcm_s16le",
                        os.path.join(meta, "banner.wav")], check=True)


def main():
    if len(sys.argv) != 4 or sys.argv[1] not in ("ui", "meta"):
        raise SystemExit(__doc__)
    (make_ui if sys.argv[1] == "ui" else make_meta)(sys.argv[2], sys.argv[3])


if __name__ == "__main__":
    main()
