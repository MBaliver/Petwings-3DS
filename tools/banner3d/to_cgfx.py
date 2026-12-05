#!/usr/bin/env python3
"""glTF -> CGFX for the HOME Menu banner: pycgfx plus the fixes real hardware needs.

pycgfx issue #2 (tests on a New 3DS XL) and our own first banner showed:
  * the HOME Menu spins every 3D banner around the vertical axis; a scene of flat
    layers at different depths falls apart. Every bone becomes a ScreenViewpoint
    billboard (with the local/world matrix flags), so the scene keeps facing the
    viewer; make_scene.py puts all vertices in scene space with pivots at the origin.
  * RGBA4 (pycgfx's default) bands the art: RGBA5551 for cut-out layers, RGB565
    for opaque ones (same size).
  * lit materials darken flat art as the light moves: combiner stages 1 and 2 go
    back to "previous", leaving texture x vertex colour (the egg's shading is baked
    into its vertex colours).
  * texture/vertex data not starting on a multiple of 128 bytes froze the HOME
    Menu on that console: the IMAG block and every blob in it are aligned to 128.

usage: to_cgfx.py <in.glb> <out.cgfx>
"""
import os, sys
sys.path.insert(0, os.environ.get("PYCGFX") or os.path.join(os.path.dirname(__file__), "..", "..", "ref", "pycgfx"))

import gltflib
import main as pycgfx
from cgfx import swizzler
from cgfx.shared import StringTable
from cgfx.mtob import CullMode, PicaCommand
from cgfx.sobj import BillboardMode, BoneFlag
from cgfx.txob import TextureFormat

ALIGN = 128

# ---- texture format: 5551 when the image has any transparency, else 565
_to_txob = swizzler.to_txob
def to_txob(im, format=None, mipmaps=1):
    rgba = im.convert("RGBA")
    opaque = rgba.getextrema()[3][0] == 255
    return _to_txob(im, TextureFormat.RGB565 if opaque else TextureFormat.RGBA5551, mipmaps)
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


def main():
    src, dst = sys.argv[1], sys.argv[2]
    gltf = gltflib.GLTF.load(src, load_file_resources=True)
    cgfx = pycgfx.convert_gltf(gltf)
    for model_name in cgfx.data.models:
        cmdl = cgfx.data.models[model_name]
        for m in cmdl.materials:
            mat = cmdl.materials[m]
            mat.rasterization.cull_mode = CullMode.Never
            mat.rasterization.command = PicaCommand(CullMode.Never, 0x00010040)
            fs = mat.fragment_shader
            for st in (1, 2):   # unlit: pass stage 0 (texture x vertex colour) through
                c = fs.texture_combiners[st]
                c.src_rgb = c.src_alpha = 0xFFF
                c.combine_rgb = c.combine_alpha = 0
    data = write(cgfx)
    imag = data.rfind(b"IMAG")
    print(f"{dst}: {len(data)} bytes, IMAG content at {imag + 8} ({(imag + 8) % ALIGN} mod {ALIGN})")
    if len(data) >= 0x80000:
        sys.exit("CGFX >= 512 KB, the HOME Menu will not load it")
    open(dst, "wb").write(data)


if __name__ == "__main__":
    main()
