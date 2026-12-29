# PetWings 3DS

<img src="docs/img/gameplay.gif" width="400" alt="PetWings 3DS gameplay: episodes 1, 2 and 3">

A Nintendo 3DS port of **PetWings 1.3**, the freeware arcade shooter by Saito Games (1999).
The game plays on the top screen; the touch screen shows your hearts, potions and shot power,
and holds every menu.

**[Site and install QR code](https://mbaliver.github.io/Petwings-3DS/)** ·
**[Download the CIA](https://github.com/MBaliver/Petwings-3DS/releases/latest)**

| | | |
|:---:|:---:|:---:|
| <img src="docs/img/shot-title.png" width="240" alt="Title menu"> | <img src="docs/img/shot-game.png" width="240" alt="Playing episode 1"> | <img src="docs/img/shot-options.png" width="240" alt="Options"> |
| Pick an episode | Play on top, status below | Options |

## Stereoscopic 3D

<img src="docs/img/stereo.gif" width="400" alt="The left and right eye's pictures, one after the other">

Raise the 3D slider and the game gets real depth (above: what each eye sees, alternating). The
scenery is bent into relief, the formation hovers far behind the pet, enemies dive out of the
screen, explosions throw sparks at you, "GET READY" and the logo are solid blocks, and snow, dust
and embers drift through the whole scene.

**3D settings** is in Options (with a live demo on the top screen) and in the pause menu (over the
paused game):

| | |
|---|---|
| Stereo 3D | On or off |
| Depth, Pop-out | 0 to 10: how far things go into the screen and come out of it |
| Scenery relief | The photos follow a depth map instead of being flat |
| Shadows | Characters cast shadows on the scenery |
| Perspective | Near things are bigger, far ones smaller |
| Solid letters | Logos and messages have thickness |
| Sparks | Explosions and power-ups throw sparks out of the screen |
| Snow & dust | Particles at every depth, different in each episode |
| Look around | The layers slide as the pet moves |
| Impacts | Hits jolt the scene; power-ups and cleared stages bring the pet out |
| Diving foes | Attacking enemies come out of the screen on their way down |

The rules of the game don't change: whatever can touch the pet is at the pet's depth when it gets
there. With the slider down the picture is the same as before. The 2DS models have no 3D screen, so
they don't show these settings.

3D has been tested in an emulator only, not on a console yet, so 1.2 is a
[pre-release](https://github.com/MBaliver/Petwings-3DS/releases/tag/v1.2) for now. Reports are welcome.

## Install

You need a 3DS with custom firmware (Luma3DS).

- **CIA:** install `PetWings-3DS.cia` from the [latest release](https://github.com/MBaliver/Petwings-3DS/releases/latest)
  with FBI. With the console online you can skip the SD card: FBI > Remote Install > Scan QR Code,
  and scan the code on the [site](https://mbaliver.github.io/Petwings-3DS/).
- **Homebrew Launcher:** copy `PetWings-3DS.3dsx` to `/3ds/` on the SD card.

The game data is inside both files. Scores and settings are kept in the game's own save data (the .3dsx build keeps them in `sdmc:/3ds/petwings/`).

## Controls

| | |
|---|---|
| Circle Pad / +Control Pad | Move; choose in menus |
| A (in play: any face or shoulder button) | Shoot; confirm |
| B | Back, cancel, delete a letter |
| START | Pause; finish typing your name |
| Touch screen | Every button on it works by touch |

Options: **Layout** (3DS: closer camera with the status on the touch screen; Original: the PC
framing with its own HUD), **Widescreen** (Expanded or Borders), music and sound volume.

## Versions

- **1.2:** stereoscopic 3D, with its own settings page in Options and in the pause menu.
- **1.1.1:** Old 3DS / 2DS optimization and audio core fix (half-resolution `400×240` software
  rendering path for Old 3DS hits 60 fps even on boss stages, while New 3DS keeps full `800×480` +
  bilinear); redesigned non-rotating stereoscopic 3D HOME Menu banner with the mascot smoothly
  hovering above the cloud and logo.
- **1.1:** touch-screen menus redrawn: white cards with orange accents, one selector, buttons
  that sink when pressed, volume bars, a two-step "Quit to title", the name you are typing shown
  on the record screen, high-resolution hearts and potion. 3D banner on the HOME Menu.
- **1.0:** first release: 3DS layout and camera, status on the touch screen. Tag `v1.0`.

All CIAs are in [`dist/`](dist) and on the releases page.

## Build

Requires devkitARM with libctru, citro2d and citro3d, and Python 3.

```sh
cd 3ds
./build.sh            # PetWings-3DS.3dsx and PetWings-3DS.cia
```

The 3D banner needs Pillow, numpy, gltflib and a checkout of
[pycgfx](https://github.com/skyfloogle/pycgfx): `PYCGFX=/path/to/pycgfx ./build.sh`.
Without them, `make cia BANNER=2d` uses the flat banner.

Where things are:

- `src/`: the game, rebuilt from the original executable with the help of its debug symbols
  (class and method names follow the original: `JGame`, `JEnemyChara`, `JBossChara01`...).
- `3ds/source/platform_3ds.cpp`: video, input, sound and the touch-screen UI.
- `3ds/source/stereo.cpp`: stereoscopic 3D. It redraws the game's recorded drawing calls on the GPU,
  once per eye, with a depth for each kind of thing. `tools/make_3ds_relief.py` makes the depth maps.
- `3ds/uikit/`: the UI pieces, baked by `tools/make_3ds_uikit.py` (needs Pillow; only run it to
  change the look).
- `tools/banner3d/`: builds the HOME Menu banner model from the game's bitmaps.
- `data/`: graphics, sounds, music and level scripts extracted from PetWings 1.3
  (`tools/extract_resources.py`, `tools/prepare_data.py`).

## Credits

PetWings is © Saito Games and was released as freeware; its graphics, sounds, music and level
data are included here as they came with the game. This port is by MBaliver and is not
affiliated with Saito Games. `third_party/stb_vorbis.c` is by Sean Barrett (public domain / MIT).

## License

The port's code and tools are under the [MIT License](LICENSE). The game data in `data/` is
© Saito Games freeware and is not covered by that license.
