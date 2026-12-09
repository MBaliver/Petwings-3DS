#!/usr/bin/env python3
"""Builds the 3D HOME Menu banner scene as a .glb for pycgfx (see to_cgfx.py).

Non-rotating, stereoscopic-3D layered diorama (every bone is billboarded in
to_cgfx.py so the banner always faces the viewer like Ocarina of Time 3D):
  back   (z = -2.2): fluffy shaded cumulus cloud
  middle (z =  0.0): the PetWings mascot (bitmap 187), smoothly bobbing up and down
  front  (z = +3.2): the PetWings logo between its golden wings (bitmaps 195-197)

usage: make_scene.py <data dir> <out.glb> [preview_dark.png] [preview_light.png]
"""
import io, json, math, os, struct, sys
from PIL import Image, ImageDraw, ImageFilter

DATA, OUT = sys.argv[1], sys.argv[2]
PREVIEW_DARK = sys.argv[3] if len(sys.argv) > 3 else None
PREVIEW_LIGHT = sys.argv[4] if len(sys.argv) > 4 else None

CAM_Z, CAM_Y, TAN = 44.786, 1.0, math.tan(math.radians(15))
ASPECT = 5 / 3

def half_h(z): return (CAM_Z - z) * TAN
def half_w(z): return half_h(z) * ASPECT


def pow2(n):
    p = 8
    while p < n:
        p *= 2
    return p


def bleed_rgb(im, passes=4):
    """Copy RGB of opaque pixels into adjacent alpha==0 pixels so bilinear
    filtering never pulls dark black fringes from transparent texels."""
    im = im.copy()
    w, h = im.size
    px = im.load()
    for _ in range(passes):
        updates = []
        for y in range(h):
            for x in range(w):
                if px[x, y][3] != 0:
                    continue
                r = g_ = b = n = 0
                for dy in (-1, 0, 1):
                    ny = y + dy
                    if ny < 0 or ny >= h:
                        continue
                    for dx in (-1, 0, 1):
                        if dx == 0 and dy == 0:
                            continue
                        nx = x + dx
                        if 0 <= nx < w:
                            pr, pg, pb, pa = px[nx, ny]
                            if pa > 0:
                                r += pr; g_ += pg; b += pb; n += 1
                if n:
                    updates.append((x, y, (r // n, g_ // n, b // n, 0)))
        if not updates:
            break
        for x, y, c in updates:
            px[x, y] = c
    return im


def pad_canvas(im, max_w=256, max_h=256, margin=2, hard_alpha=True):
    """Fit image inside a power-of-two canvas with a transparent safety margin.
    Returns (canvas, u0, v0, u1, v1) covering the cropped art region."""
    W = min(max_w, pow2(im.width + margin * 2))
    H = min(max_h, pow2(im.height + margin * 2))
    avail_w, avail_h = W - margin * 2, H - margin * 2
    if im.width > avail_w or im.height > avail_h:
        s = min(avail_w / im.width, avail_h / im.height)
        nw = max(1, round(im.width * s))
        nh = max(1, round(im.height * s))
        im = bleed_rgb(im, passes=3)
        im = im.resize((nw, nh), Image.LANCZOS)
        if hard_alpha:
            im.putalpha(im.getchannel("A").point(lambda a: 255 if a >= 128 else 0))
    c = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    c.paste(im, (margin, margin))
    c = bleed_rgb(c, passes=3)
    # Re-clamp alpha to exact 0/255 if hard_alpha, preserving bled RGB in transparent pixels
    if hard_alpha:
        a = c.getchannel("A").point(lambda v: 255 if v >= 128 else 0)
        c.putalpha(a)
    u0 = margin / W
    v0 = margin / H
    u1 = (margin + im.width) / W
    v1 = (margin + im.height) / H
    return c, u0, v0, u1, v1


def bitmap(name):
    """Load a game bitmap as RGBA; top-left pixel colour is transparent."""
    im = Image.open(os.path.join(DATA, "gfx", name + ".bmp")).convert("RGBA")
    key = im.getpixel((0, 0))
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            if px[x, y] == key:
                px[x, y] = (0, 0, 0, 0)
    return im


def fit(im, max_w, max_h):
    """Down-scale cleanly to fit inside (max_w, max_h) with edge color bleed."""
    im = im.crop(im.getbbox())
    s = min(1.0, max_w / im.width, max_h / im.height)
    nw = max(1, round(im.width * s))
    nh = max(1, round(im.height * s))
    im = bleed_rgb(im, passes=3)
    im = im.resize((nw, nh), Image.LANCZOS)
    im.putalpha(im.getchannel("A").point(lambda a: 255 if a >= 128 else 0))
    return im.crop(im.getbbox())


def pet_art():
    im = bitmap("187")
    return fit(im, 240, 152)


def logo_art():
    # Same arrangement as the title screen: wings 400 px apart, wordmark 20 px lower
    c = Image.new("RGBA", (620, 240), (0, 0, 0, 0))
    for name, cx, cy in (("197", 110, 118), ("196", 510, 118), ("195", 310, 138)):
        im = bitmap(name)
        c.alpha_composite(im, (cx - im.width // 2, cy - im.height // 2))
    return fit(c, 250, 120)


def cloud_art():
    """Soft, fluffy cumulus cloud rendered at 4x supersampling with layered sky
    shading and smooth antialiased alpha (encoded as RGBA4 + BLEND)."""
    W, H, k = 248, 108, 4
    base = Image.new("RGBA", (W * k, H * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(base)

    # Billowy cloud puffs (cx, cy, rx, ry)
    puffs = [
        (42, 66, 30, 24),
        (78, 52, 36, 32),
        (124, 42, 44, 38),
        (170, 52, 36, 32),
        (206, 66, 30, 24),
        (72, 74, 38, 22),
        (124, 76, 48, 24),
        (176, 74, 38, 22),
    ]

    # Soft sky-blue outer contour so the cloud stands out cleanly on light themes
    for cx, cy, rx, ry in puffs:
        d.ellipse([(cx - rx - 3) * k, (cy - ry - 3) * k,
                   (cx + rx + 3) * k, (cy + ry + 3) * k], fill=(116, 168, 232, 255))

    # Main bright white cloud body
    body = Image.new("RGBA", (W * k, H * k), (0, 0, 0, 0))
    bd = ImageDraw.Draw(body)
    for cx, cy, rx, ry in puffs:
        bd.ellipse([(cx - rx) * k, (cy - ry) * k,
                    (cx + rx) * k, (cy + ry) * k], fill=(255, 255, 255, 255))

    # Soft pastel-blue underside shading (blur alpha only so RGB never mixes with black)
    shade_mask = Image.new("L", (W * k, H * k), 0)
    sd = ImageDraw.Draw(shade_mask)
    sd.rectangle([0, 68 * k, W * k, H * k], fill=255)
    shade_mask = shade_mask.filter(ImageFilter.GaussianBlur(radius=6 * k))
    body_a = body.getchannel("A")
    clipped_a = Image.composite(shade_mask, Image.new("L", shade_mask.size, 0), body_a)
    shade = Image.new("RGBA", (W * k, H * k), (192, 224, 255, 255))
    shade.putalpha(clipped_a)

    base.alpha_composite(body)
    base.alpha_composite(shade)

    im = base.resize((W, H), Image.LANCZOS)
    return im.crop(im.getbbox())


# ---------------------------------------------------------------- glTF builder

class Glb:
    def __init__(s):
        s.bin = bytearray()
        s.j = {
            "asset": {"version": "2.0"},
            "scene": 0,
            "scenes": [{"nodes": []}],
            "nodes": [],
            "meshes": [],
            "materials": [],
            "textures": [],
            "images": [],
            # Bilinear filtering (9729 = LINEAR), CLAMP_TO_EDGE (33071)
            "samplers": [{"magFilter": 9729, "minFilter": 9729, "wrapS": 33071, "wrapT": 33071}],
            "accessors": [],
            "bufferViews": [],
            "buffers": [],
            "animations": [],
        }

    def view(s, data, target=None):
        while len(s.bin) % 4:
            s.bin.append(0)
        bv = {"buffer": 0, "byteOffset": len(s.bin), "byteLength": len(data)}
        if target:
            bv["target"] = target
        s.bin += data
        s.j["bufferViews"].append(bv)
        return len(s.j["bufferViews"]) - 1

    def acc(s, vals, typ, comp=5126, target=None):
        n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[typ]
        flat = [v for t in vals for v in (t if n > 1 else (t,))]
        fmt = {5126: "f", 5123: "H"}[comp]
        a = {
            "bufferView": s.view(struct.pack(f"<{len(flat)}{fmt}", *flat), target),
            "componentType": comp,
            "count": len(vals),
            "type": typ,
        }
        if typ == "VEC3" or (typ == "SCALAR" and comp == 5126):
            cols = list(zip(*vals)) if n > 1 else [vals]
            a["min"] = [min(c) for c in cols]
            a["max"] = [max(c) for c in cols]
        s.j["accessors"].append(a)
        return len(s.j["accessors"]) - 1

    def image(s, im, name):
        b = io.BytesIO()
        im.save(b, "PNG")
        s.j["images"].append({"name": name, "mimeType": "image/png", "bufferView": s.view(b.getvalue())})
        s.j["textures"].append({"source": len(s.j["images"]) - 1, "sampler": 0})
        return len(s.j["textures"]) - 1

    def material(s, name, tex, alpha_mode="MASK"):
        m = {
            "name": name,
            "doubleSided": False,
            "pbrMetallicRoughness": {
                "baseColorTexture": {"index": tex},
                "metallicFactor": 0,
                "roughnessFactor": 1.0,
            },
        }
        if alpha_mode == "MASK":
            m["alphaMode"] = "MASK"
            m["alphaCutoff"] = 0.5
        elif alpha_mode == "BLEND":
            m["alphaMode"] = "BLEND"
        s.j["materials"].append(m)
        return len(s.j["materials"]) - 1

    def mesh(s, pos, nrm, uv, idx, mat, name=None, col=None):
        cols = col if col is not None else [(1.0, 1.0, 1.0, 1.0)] * len(pos)
        attrs = {
            "POSITION": s.acc(pos, "VEC3", 5126, 34962),
            "NORMAL": s.acc(nrm, "VEC3", 5126, 34962),
            "TEXCOORD_0": s.acc(uv, "VEC2", 5126, 34962),
            "COLOR_0": s.acc(cols, "VEC4", 5126, 34962),
        }
        s.j["meshes"].append({
            "primitives": [{
                "attributes": attrs,
                "indices": s.acc(idx, "SCALAR", 5123, 34963),
                "material": mat,
            }],
            "name": name or s.j["materials"][mat]["name"],
        })
        return len(s.j["meshes"]) - 1

    def node(s, name, mesh=None, t=(0, 0, 0)):
        n = {"name": name, "translation": list(t)}
        if mesh is not None:
            n["mesh"] = mesh
        s.j["nodes"].append(n)
        i = len(s.j["nodes"]) - 1
        s.j["scenes"][0]["nodes"].append(i)
        return i

    def anim_translation(s, name, node_idx, times, positions):
        in_acc = s.acc(times, "SCALAR", 5126, None)
        out_acc = s.acc(positions, "VEC3", 5126, None)
        s.j["animations"].append({
            "name": name,
            "samplers": [{"input": in_acc, "output": out_acc, "interpolation": "LINEAR"}],
            "channels": [{"sampler": 0, "target": {"node": node_idx, "path": "translation"}}],
        })

    def save(s, path):
        while len(s.bin) % 4:
            s.bin.append(0)
        s.j["buffers"] = [{"byteLength": len(s.bin)}]
        for k in [k for k, v in s.j.items() if v == []]:
            del s.j[k]
        js = json.dumps(s.j).encode()
        while len(js) % 4:
            js += b" "
        body = (
            struct.pack("<II", len(js), 0x4E4F534A)
            + js
            + struct.pack("<II", len(s.bin), 0x004E4942)
            + bytes(s.bin)
        )
        with open(path, "wb") as f:
            f.write(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body)


g = Glb()
previews = []


def sprite_plane(name, im, cx, cy, z, height, alpha_mode="MASK", max_h=256):
    """Single clean front-facing quad in scene space (pivot at origin)."""
    hard = alpha_mode == "MASK"
    tex_im, u0, v0, u1, v1 = pad_canvas(im, max_w=256, max_h=max_h, margin=2, hard_alpha=hard)
    mat = g.material(name, g.image(tex_im, name), alpha_mode=alpha_mode)
    w = height * im.width / im.height
    hw, hh = w / 2.0, height / 2.0
    pos = [
        (cx - hw, cy - hh, z),
        (cx + hw, cy - hh, z),
        (cx + hw, cy + hh, z),
        (cx - hw, cy + hh, z),
    ]
    nrm = [(0.0, 0.0, 1.0)] * 4
    uv = [(u0, v1), (u1, v1), (u1, v0), (u0, v0)]
    idx = [0, 1, 2, 0, 2, 3]
    m = g.mesh(pos, nrm, uv, idx, mat, name=name)
    node_idx = g.node(name, m)
    previews.append((z, im, cx - hw, cy + hh, w, height))
    return node_idx


# Define MASK layers before BLEND layers so pycgfx's translucent sort does not
# reorder nodes relative to the skeleton sibling chain.

# 1. Middle layer: PetWings mascot hovering above the cloud
pet = pet_art()
pet_node = sprite_plane("pet", pet, 0.2, CAM_Y + 4.2, 0.0, 10.2, alpha_mode="MASK", max_h=256)

# Smooth 2.0 s sinusoidal up-and-down bobbing animation (120 exact frames at 60 fps)
PERIOD = 2.0
STEPS = 16
AMP = 0.75
times = [PERIOD * i / STEPS for i in range(STEPS + 1)]
positions = [(0.0, AMP * math.sin(2.0 * math.pi * i / STEPS), 0.0) for i in range(STEPS + 1)]
positions[-1] = (0.0, 0.0, 0.0)
g.anim_translation("pet_bob", pet_node, times, positions)

# 2. Front layer: PetWings logo with golden wings popping forward in 3D
lg = logo_art()
sprite_plane("logo", lg, 0.0, CAM_Y - 3.6, 3.2, 7.8, alpha_mode="MASK", max_h=128)

# 3. Back layer: fluffy shaded cloud (RGBA4 + BLEND, soft antialiased edges)
cl = cloud_art()
sprite_plane("cloud", cl, 0.0, CAM_Y - 4.0, -2.2, 7.6, alpha_mode="BLEND", max_h=128)

g.save(OUT)


def write_preview(path, bg_col):
    W, H = 400, 240
    pv = Image.new("RGBA", (W, H), bg_col)

    def proj(x, y, z):
        s = 1 / (half_h(z) * 2) * H
        return W / 2 + x * s, H / 2 - (y - CAM_Y) * s, s

    for z, im, x0, y0, w, h in sorted(previews, key=lambda p: p[0]):
        px, py, s = proj(x0, y0, z)
        pv.alpha_composite(
            im.resize((max(1, round(w * s)), max(1, round(h * s))), Image.LANCZOS),
            (round(px), round(py)),
        )
    pv.save(path)


if PREVIEW_DARK:
    write_preview(PREVIEW_DARK, (24, 28, 44, 255))
if PREVIEW_LIGHT:
    write_preview(PREVIEW_LIGHT, (236, 238, 242, 255))
print("ok", OUT)
