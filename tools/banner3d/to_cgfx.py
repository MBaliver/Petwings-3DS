#!/usr/bin/env python3
"""glTF -> CGFX for the HOME Menu banner: pycgfx plus the fixes real hardware needs.

pycgfx issue #2 (tests on a New 3DS XL) and our own hardware tests showed:
  * the HOME Menu spins every 3D banner around the vertical axis; to keep our
    layered diorama facing the viewer without rotating, every non-root bone
    becomes a ScreenViewpoint billboard (with the local/world matrix flags)
    while vertices stay in scene space and pivots sit on the Y axis (0, y, 0).
  * RGBA4 for smooth-alpha layers (cloud), RGBA5551 for crisp 1-bit cutout
    layers (mascot, logo), RGB565 for opaque layers (RGBA8 is broken on HOME Menu).
  * lit materials darken flat art as the light moves: combiner stages 1 and 2 go
    back to "previous", leaving texture x vertex colour.
  * pycgfx's translation animation has a typo leaving pos_z.start_frame unset
    and never enables SkeletonFlag.IsTranslateAnimationEnabled: we fix both here.
  * texture/vertex data not starting on a multiple of 128 bytes freezes the HOME
    Menu on real hardware: the IMAG block and every blob in it are aligned to 128.

usage: to_cgfx.py <in.glb> <out.cgfx>
"""
import os, sys
sys.path.insert(0, os.environ.get("PYCGFX") or os.path.join(os.path.dirname(__file__), "..", "..", "ref", "pycgfx"))

import gltflib
import main as pycgfx
from cgfx import swizzler
from cgfx.canm import RepeatMethod
from cgfx.mtob import CullMode, PicaCommand
from cgfx.shared import StringTable
from cgfx.sobj import BillboardMode, BoneFlag, SkeletonFlag
from cgfx.txob import TextureFormat

ALIGN = 128

# ---- texture format: RGB565 opaque, RGBA4 smooth alpha, RGBA5551 1-bit cutout
_to_txob = swizzler.to_txob
def to_txob(im, format=None, mipmaps=1):
    rgba = im.convert("RGBA")
    alpha = rgba.getchannel("A")
    lo, hi = alpha.getextrema()
    if lo == 255:
        fmt = TextureFormat.RGB565
    else:
        hist = alpha.histogram()
        has_mid = any(hist[1:255])
        fmt = TextureFormat.RGBA4 if has_mid else TextureFormat.RGBA5551
    return _to_txob(im, fmt, mipmaps)
pycgfx.swizzler.to_txob = to_txob


class AlignedTable(StringTable):
    """IMAG table: every blob padded to ALIGN, content starting on ALIGN."""
    @staticmethod
    def correct(s):
        if isinstance(s, str):
            return s.encode() + b"\0"
        return s + b"\0" * (-len(s) % ALIGN)

    def prepare(self, offset):
        self.offset = offset
        self.padding = 0
        return offset + self.total


def write(cgfx) -> bytes:
    strings = StringTable()
    imag = AlignedTable()
    offset = cgfx.prepare(0, strings, imag)
    offset = strings.prepare(offset)
    # strings.prepare pads so that the IMAG content lands on 16; widen to ALIGN
    if not imag.empty():
        extra = -(offset + 8) % ALIGN
        strings.padding += extra
        strings.total += extra
        offset += extra
    cgfx.data.section_size = offset - cgfx.data.offset
    if not imag.empty():
        cgfx.header.nr_blocks = 2
        offset += 8  # IMAG header
        assert offset % ALIGN == 0
    offset = imag.prepare(offset)
    cgfx.header.file_size = offset
    data = cgfx.write(strings, imag)
    data += strings.write()
    if not imag.empty():
        data += b"IMAG" + imag.size().to_bytes(4, "little") + imag.write()
    return data


def verify_dict(d, label):
    """Simulate NW4C Patricia trie lookup for every entry in a DICT."""
    nodes = d.dict.nodes
    if len(nodes) <= 1:
        return
    for idx in range(1, len(nodes)):
        target = nodes[idx].name
        tb = target.encode()
        cur = nodes[0].left_index
        prev_bit = 0x7FFFFFFF
        steps = 0
        while cur != 0 and nodes[cur].refbit < prev_bit and steps <= len(nodes):
            prev_bit = nodes[cur].refbit
            byte_i = prev_bit >> 3
            bit_i = prev_bit & 7
            bit = (tb[byte_i] >> bit_i) & 1 if byte_i < len(tb) else 0
            cur = nodes[cur].right_index if bit else nodes[cur].left_index
            steps += 1
        if cur != idx or nodes[cur].name != target:
            sys.exit(f"Corrupted Patricia trie in {label}: lookup({target!r}) -> idx={cur} ({nodes[cur].name!r})")


def main():
    src, dst = sys.argv[1], sys.argv[2]
    gltf = gltflib.GLTF.load(src, load_file_resources=True)
    cgfx = pycgfx.convert_gltf(gltf)
    for model_name in cgfx.data.models:
        cmdl = cgfx.data.models[model_name]
        # pycgfx sorts bones.dict.nodes[2:] for BLEND ordering without rebuilding
        # the Patricia trie, which makes HOME Menu bone lookups return NULL.
        cmdl.skeleton.bones.dict.regenerate()
        verify_dict(cmdl.skeleton.bones, f"{model_name}.bones")
        verify_dict(cmdl.materials, f"{model_name}.materials")
        cmdl.skeleton.flags |= SkeletonFlag.IsTranslateAnimationEnabled
        for bname in cmdl.skeleton.bones:
            bone = cmdl.skeleton.bones[bname]
            if bone is not cmdl.skeleton.root_bone:
                bone.billboard_mode = BillboardMode.ScreenViewpoint
                bone.flags &= ~(BoneFlag.IsIdentity | BoneFlag.IsTranslateZero)
                bone.flags |= (
                    BoneFlag.IsNeedRendering
                    | BoneFlag.IsLocalMatrixCalculate
                    | BoneFlag.IsWorldMatrixCalculate
                )
        for m in cmdl.materials:
            mat = cmdl.materials[m]
            mat.rasterization.cull_mode = CullMode.Never
            mat.rasterization.command = PicaCommand(CullMode.Never, 0x00010040)
            fs = mat.fragment_shader
            for st in (1, 2):   # unlit: pass stage 0 (texture x vertex colour) through
                c = fs.texture_combiners[st]
                c.src_rgb = c.src_alpha = 0xFFF
                c.combine_rgb = c.combine_alpha = 0

    for aname in cgfx.data.skeletal_animations:
        anim = cgfx.data.skeletal_animations[aname]
        anim.looping = True
        for mname in anim.member_animations_data:
            mb = anim.member_animations_data[mname]
            for curve in (
                mb.pos_x, mb.pos_y, mb.pos_z,
                mb.rot_x, mb.rot_y, mb.rot_z,
                mb.scale_x, mb.scale_y, mb.scale_z,
            ):
                if curve is not None and hasattr(curve, "start_frame"):
                    curve.start_frame = 0.0
                    curve.end_frame = anim.frame_size
                    curve.pre_repeat_method = RepeatMethod.Repeat
                    curve.post_repeat_method = RepeatMethod.Repeat
                    for seg in getattr(curve, "segments", ()):
                        seg.start_frame = 0.0
                        seg.end_frame = anim.frame_size
        verify_dict(anim.member_animations_data, f"skeletal_anim.{aname}")

    verify_dict(cgfx.data.models, "models")
    verify_dict(cgfx.data.textures, "textures")
    verify_dict(cgfx.data.skeletal_animations, "skeletal_animations")

    data = write(cgfx)
    imag = data.rfind(b"IMAG")
    print(f"{dst}: {len(data)} bytes, IMAG content at {imag + 8} ({(imag + 8) % ALIGN} mod {ALIGN})")
    if len(data) >= 0x80000:
        sys.exit("CGFX >= 512 KB, the HOME Menu will not load it")
    with open(dst, "wb") as f:
        f.write(data)


if __name__ == "__main__":
    main()
