#!/usr/bin/env python3
"""Open Graph image for the site (docs/og.png, 1200x630), from the game's bitmaps and a screenshot.
Pixel art is only ever scaled by whole numbers. usage: make_og.py (run from the repository root; needs Pillow)"""
from PIL import Image, ImageDraw, ImageFont

W, H = 1200, 630
im = Image.new("RGB", (W, H))
tile = Image.open("docs/img/tile.png").convert("RGB")
for y in range(0, H, tile.height):
    for x in range(0, W, tile.width): im.paste(tile, (x, y))
im = im.convert("RGBA")
d = ImageDraw.Draw(im)

# the two screens, 1:1, in a dark shell
shot = Image.open("docs/img/shot-game.png").convert("RGB")            # 400x480: top 400x240, bottom 320x240 centred
d.rounded_rectangle([724, 41, 1166, 589], 22, fill=(16, 18, 22))
im.paste(shot.crop((0, 0, 400, 240)), (745, 62)); im.paste(shot.crop((40, 240, 360, 480)), (785, 328))

logo = Image.open("docs/img/logo.png").convert("RGBA"); im.alpha_composite(logo, (58, 44))
pet = Image.open("docs/img/pet.png").convert("RGBA"); im.alpha_composite(pet, (176, 290))

# the UI's own header pill
f = ImageFont.truetype("/usr/share/fonts/gsfonts/NimbusSans-Bold.otf", 34)
t = "Free  ·  v1.1"
tw = d.textlength(t, font=f); x0, y0, hh = 64, 532, 58
d.rounded_rectangle([x0, y0, x0 + tw + 56, y0 + hh], hh // 2, fill=(224, 127, 8))
d.rounded_rectangle([x0 + 4, y0 + 4, x0 + tw + 52, y0 + hh - 4], hh // 2 - 4, fill=(255, 255, 255))
d.text((x0 + 28, y0 + hh / 2), t, font=f, fill=(176, 80, 20), anchor="lm")
im.convert("RGB").save("docs/og.png")
