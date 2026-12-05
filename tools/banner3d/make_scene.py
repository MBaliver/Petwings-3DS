#!/usr/bin/env python3
"""Builds the 3D HOME Menu banner scene as a .glb for pycgfx (see to_cgfx.py).

Three thick cut-outs made from the game's own bitmaps (data/gfx), readable from both sides
because the HOME Menu spins the banner:
  centre : the pet in its title-screen flying pose (bitmap 187)
  below  : a white cloud for it to fly over
  front and back: the PetWings logo between its two wings (bitmaps 195, 196, 197)

usage: make_scene.py <data dir> <out.glb> [preview_dark.png] [preview_light.png]
"""
import io, json, math, os, struct, sys
from PIL import Image, ImageDraw

DATA, OUT = sys.argv[1], sys.argv[2]
PREVIEW_DARK = sys.argv[3] if len(sys.argv) > 3 else None
PREVIEW_LIGHT = sys.argv[4] if len(sys.argv) > 4 else None

CAM_Z, CAM_Y, TAN = 44.786, 1.0, math.tan(math.radians(15))
ASPECT = 5 / 3

def half_h(z): return (CAM_Z - z) * TAN
def half_w(z): return half_h(z) * ASPECT

DARK_OUT = (16, 28, 70, 255)

def pow2(n):
    p = 8
    while p < n: p *= 2
    return p

def pad(im):
    """Paste into a power-of-two canvas (at most 256); returns (canvas, u1, v1) of the used area."""
    W, H = min(256, pow2(im.width)), min(256, pow2(im.height))
    if im.width > W or im.height > H:
        s = min(W / im.width, H / im.height)
        im = im.resize((max(1, int(im.width * s)), max(1, int(im.height * s))), Image.LANCZOS)
        im.putalpha(im.getchannel("A").point(lambda a: 255 if a >= 128 else 0))
    c = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    c.paste(im, (0, 0))
    return c, im.width / W, im.height / H

def bitmap(name):
    """A game bitmap as RGBA; its top-left colour is the transparent one."""
    im = Image.open(os.path.join(DATA, "gfx", name + ".bmp")).convert("RGBA")
    key = im.getpixel((0, 0))
    px = im.load()
    for y in range(im.height):
        for x in range(im.width):
            if px[x, y] == key: px[x, y] = (0, 0, 0, 0)
    return im

def fit(im, w):
    """Down-scale to width w with hard alpha (the banner textures are 1-bit alpha)."""
    im = im.resize((w, max(1, round(im.height * w / im.width))), Image.LANCZOS)
    im.putalpha(im.getchannel("A").point(lambda a: 255 if a >= 128 else 0))
    return im.crop(im.getbbox())

def pet_art():
    im = bitmap("187")
    return fit(im.crop(im.getbbox()), 200)

def logo_art():
    # same arrangement as the title screen: wings 400 px apart, wordmark 20 px lower
    c = Image.new("RGBA", (600, 226), (0, 0, 0, 0))
    for name, cx, cy in (("197", 100, 113), ("196", 500, 113), ("195", 300, 133)):
        im = bitmap(name)
        c.alpha_composite(im, (cx - im.width // 2, cy - im.height // 2))
    return fit(c.crop(c.getbbox()), 254)

def cloud_art():
    W, H, k = 220, 56, 4
    im = Image.new("RGBA", (W * k, H * k), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    puffs = [(28, 38, 20), (62, 30, 26), (104, 26, 28), (146, 30, 26), (184, 36, 22), (110, 42, 30), (70, 44, 22), (150, 44, 22)]
    for cx, cy, r in puffs:
        d.ellipse([(cx - r - 2) * k, (cy - r - 2) * k, (cx + r + 2) * k, (cy + r + 2) * k], fill=(120, 170, 235, 255))
    for cx, cy, r in puffs:
        d.ellipse([(cx - r) * k, (cy - r) * k, (cx + r) * k, (cy + r) * k], fill=(255, 255, 255, 255))
    for cx, cy, r in puffs[:5]:
        d.ellipse([(cx - r + 5) * k, (cy + 4) * k, (cx + r - 5) * k, (cy + r - 1) * k], fill=(214, 232, 252, 255))
    im = im.resize((W, H), Image.LANCZOS)
    im.putalpha(im.getchannel("A").point(lambda a: 255 if a >= 128 else 0))
    return im.crop(im.getbbox())

# ---------------------------------------------------------------- glTF builder

class Glb:
    def __init__(s):
        s.bin = bytearray(); s.j = {"asset": {"version": "2.0"}, "scene": 0, "scenes": [{"nodes": []}],
                                    "nodes": [], "meshes": [], "materials": [], "textures": [], "images": [],
                                    "samplers": [{"magFilter": 9728, "minFilter": 9728, "wrapS": 33071, "wrapT": 33071}],
                                    "accessors": [], "bufferViews": [], "buffers": [], "animations": []}
    def view(s, data, target=None):
        while len(s.bin) % 4: s.bin.append(0)
        bv = {"buffer": 0, "byteOffset": len(s.bin), "byteLength": len(data)}
        if target: bv["target"] = target
        s.bin += data; s.j["bufferViews"].append(bv); return len(s.j["bufferViews"]) - 1
    def acc(s, vals, typ, comp=5126, target=34962):
        n = {"SCALAR": 1, "VEC2": 2, "VEC3": 3, "VEC4": 4}[typ]
        flat = [v for t in vals for v in (t if n > 1 else (t,))]
        fmt = {5126: "f", 5123: "H"}[comp]
        a = {"bufferView": s.view(struct.pack(f"<{len(flat)}{fmt}", *flat), target),
             "componentType": comp, "count": len(vals), "type": typ}
        if typ == "VEC3" or (typ == "SCALAR" and comp == 5126):
            cols = list(zip(*vals)) if n > 1 else [vals]
            a["min"] = [min(c) for c in cols]; a["max"] = [max(c) for c in cols]
        s.j["accessors"].append(a); return len(s.j["accessors"]) - 1
    def image(s, im, name):
        b = io.BytesIO(); im.save(b, "PNG")
        s.j["images"].append({"name": name, "mimeType": "image/png", "bufferView": s.view(b.getvalue())})
        s.j["textures"].append({"source": len(s.j["images"]) - 1, "sampler": 0})
        return len(s.j["textures"]) - 1
    def material(s, name, tex, opaque=False):
        m = {"name": name, "doubleSided": False,
             "pbrMetallicRoughness": {"baseColorTexture": {"index": tex}, "metallicFactor": 0, "roughnessFactor": 1.0}}
        if not opaque:
            m["alphaMode"] = "MASK"
            m["alphaCutoff"] = 0.5
        s.j["materials"].append(m); return len(s.j["materials"]) - 1
    def mesh(s, pos, nrm, uv, idx, mat, name=None, col=None):
        cols = col if col is not None else [(1.0, 1.0, 1.0, 1.0)] * len(pos)
        attrs = {"POSITION": s.acc(pos, "VEC3"), "NORMAL": s.acc(nrm, "VEC3"), "TEXCOORD_0": s.acc(uv, "VEC2"),
                 "COLOR_0": s.acc(cols, "VEC4")}
        s.j["meshes"].append({"primitives": [{"attributes": attrs,
            "indices": s.acc(idx, "SCALAR", 5123, 34963), "material": mat}], "name": name or s.j["materials"][mat]["name"]})
        return len(s.j["meshes"]) - 1
    def node(s, name, mesh=None, t=(0, 0, 0)):
        n = {"name": name, "translation": list(t)}
        if mesh is not None: n["mesh"] = mesh
        s.j["nodes"].append(n); i = len(s.j["nodes"]) - 1
        s.j["scenes"][0]["nodes"].append(i)
        return i
    def save(s, path):
        while len(s.bin) % 4: s.bin.append(0)
        s.j["buffers"] = [{"byteLength": len(s.bin)}]
        for k in [k for k, v in s.j.items() if v == []]: del s.j[k]
        js = json.dumps(s.j).encode()
        while len(js) % 4: js += b" "
        body = struct.pack("<II", len(js), 0x4E4F534A) + js + struct.pack("<II", len(s.bin), 0x004E4942) + bytes(s.bin)
        open(path, "wb").write(struct.pack("<III", 0x46546C67, 2, 12 + len(body)) + body)

g = Glb()
previews = []

RIM_TEX = g.image(Image.new("RGBA", (8, 8), (255, 255, 255, 255)), "rim")
RIM_MAT = g.material("rim", RIM_TEX, opaque=True)
RIM_MAX_DIM = 56

def sprite_mat(name, im):
    tex_im, u1, v1 = pad(im)
    return g.material(name, g.image(tex_im, name)), u1, v1

def build_rim(im, cx, cy, hw, hh, z0, z1, flip_x):
    """Build merged solid silhouette walls between z0 and z1 with baked directional shading."""
    scale = min(1.0, RIM_MAX_DIM / max(im.width, im.height))
    rw = max(1, round(im.width * scale))
    rh = max(1, round(im.height * scale))
    rim_im = im.resize((rw, rh), Image.NEAREST)
    if flip_x:
        rim_im = rim_im.transpose(Image.FLIP_LEFT_RIGHT)
    px = rim_im.load()
    sol = [[px[x, y][3] >= 128 for x in range(rw)] for y in range(rh)]

    def wx(gx): return cx - hw + (2.0 * hw * gx) / rw
    def wy(gy): return cy + hh - (2.0 * hh * gy) / rh
    def shade(c, k):
        # Quantize slightly to merge runs cleanly while keeping palette hues crisp
        r = ((c[0] >> 4) << 4) / 255.0 * k
        g_ = ((c[1] >> 4) << 4) / 255.0 * k
        b = ((c[2] >> 4) << 4) / 255.0 * k
        return (round(r, 3), round(g_, 3), round(b, 3), 1.0)

    pos, nrm, uv, col, idx = [], [], [], [], []
    def add_quad(p0, p1, p2, p3, n, c):
        base = len(pos)
        pos.extend((p0, p1, p2, p3))
        nrm.extend((n, n, n, n))
        uv.extend(((0.5, 0.5), (0.5, 0.5), (0.5, 0.5), (0.5, 0.5)))
        col.extend((c, c, c, c))
        idx.extend((base, base + 1, base + 2, base, base + 2, base + 3))

    # Horizontal boundary runs (top y=gy, bottom y=gy+1)
    for y in range(rh):
        for dy, ny, fy, k in ((-1, 1.0, y, 0.78), (1, -1.0, y + 1, 0.42)):
            wy_val = wy(fy)
            x = 0
            while x < rw:
                edge = sol[y][x] and (y + dy < 0 or y + dy >= rh or not sol[y + dy][x])
                if not edge:
                    x += 1
                    continue
                c = shade(px[x, y], k)
                x0 = x
                x += 1
                while x < rw:
                    e2 = sol[y][x] and (y + dy < 0 or y + dy >= rh or not sol[y + dy][x])
                    if not e2 or shade(px[x, y], k) != c:
                        break
                    x += 1
                xl, xr = wx(x0), wx(x)
                add_quad((xl, wy_val, z0), (xr, wy_val, z0), (xr, wy_val, z1), (xl, wy_val, z1), (0.0, ny, 0.0), c)

    # Vertical boundary runs (left x=gx, right x=gx+1)
    for x in range(rw):
        for dx, nx, fx, k in ((-1, -1.0, x, 0.58), (1, 1.0, x + 1, 0.58)):
            wx_val = wx(fx)
            y = 0
            while y < rh:
                edge = sol[y][x] and (x + dx < 0 or x + dx >= rw or not sol[y][x + dx])
                if not edge:
                    y += 1
                    continue
                c = shade(px[x, y], k)
                y0 = y
                y += 1
                while y < rh:
                    e2 = sol[y][x] and (x + dx < 0 or x + dx >= rw or not sol[y][x + dx])
                    if not e2 or shade(px[x, y], k) != c:
                        break
                    y += 1
                yt, yb = wy(y0), wy(y)
                add_quad((wx_val, yb, z0), (wx_val, yt, z0), (wx_val, yt, z1), (wx_val, yb, z1), (nx, 0.0, 0.0), c)

    return g.mesh(pos, nrm, uv, idx, RIM_MAT, col=col) if idx else None

def extruded_slab(name, im, mat_info, cx, cy, z_center, height, depth, flip_x=False, preview=True):
    """3D extruded 'bolacha': front face, readable back face, and solid colored rim."""
    mat, u1, v1 = mat_info
    w = height * im.width / im.height
    hw, hh = w / 2, height / 2
    z0, z1 = z_center - depth / 2, z_center + depth / 2

    uL, uR = (u1, 0.0) if flip_x else (0.0, u1)
    pos = [
        (cx - hw, cy - hh, z1), (cx + hw, cy - hh, z1), (cx + hw, cy + hh, z1), (cx - hw, cy + hh, z1),
        (cx - hw, cy - hh, z0), (cx + hw, cy - hh, z0), (cx + hw, cy + hh, z0), (cx - hw, cy + hh, z0),
    ]
    nrm = [(0, 0, 1)] * 4 + [(0, 0, -1)] * 4
    uv = [(uL, v1), (uR, v1), (uR, 0), (uL, 0)] * 2
    idx = [0, 1, 2, 0, 2, 3, 4, 6, 5, 4, 7, 6]

    face_mesh = g.mesh(pos, nrm, uv, idx, mat, name=name)
    g.node(name, face_mesh)

    rim_mesh = build_rim(im, cx, cy, hw, hh, z0, z1, flip_x)
    if rim_mesh is not None:
        g.node(f"{name}_rim", rim_mesh)

    if preview:
        previews.append((z_center, im, cx - hw, cy + hh, w, height))

# Centre (Z = 0, spans [-1.1, +1.1]): the pet
pet = pet_art()
pet_mat = sprite_mat("pet", pet)
extruded_slab("pet", pet, pet_mat, 0.4, CAM_Y + 3.9, 0.0, 10.0, 2.2)

# The cloud under it, front and back halves meeting at Z = 0
cl = cloud_art()
cl_mat = sprite_mat("cloud", cl)
extruded_slab("cloud_f", cl, cl_mat, 0.0, CAM_Y - 5.9,  1.2, 5.4, 2.4)
extruded_slab("cloud_b", cl, cl_mat, 0.0, CAM_Y - 5.9, -1.2, 5.4, 2.4, flip_x=True, preview=False)

# The logo, readable from both sides
lg = logo_art()
lg_mat = sprite_mat("logo", lg)
extruded_slab("logo_f", lg, lg_mat, 0.0, CAM_Y - 3.9,  3.0, 7.8, 1.2)
extruded_slab("logo_b", lg, lg_mat, 0.0, CAM_Y - 3.9, -3.0, 7.8, 1.2, flip_x=True, preview=False)

g.save(OUT)

def write_preview(path, bg_col):
    W, H = 400, 240
    pv = Image.new("RGBA", (W, H), bg_col)
    def proj(x, y, z):
        s = 1 / (half_h(z) * 2) * H
        return W / 2 + x * s, H / 2 - (y - CAM_Y) * s, s
    for z, im, x0, y0, w, h in sorted(previews, key=lambda p: p[0]):
        px, py, s = proj(x0, y0, z)
        pv.alpha_composite(im.resize((max(1, round(w * s)), max(1, round(h * s))), Image.NEAREST), (round(px), round(py)))
    pv.save(path)

if PREVIEW_DARK:
    write_preview(PREVIEW_DARK, (24, 28, 44, 255))
if PREVIEW_LIGHT:
    write_preview(PREVIEW_LIGHT, (236, 238, 242, 255))
print("ok", OUT)
