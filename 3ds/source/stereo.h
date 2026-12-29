// Stereoscopic 3D for PetWings (Nintendo 3DS).
//
// The game draws flat pictures into one 8-bit buffer. In 3D its drawing calls are taken from the
// recorded list instead (DrawList, game.h): every sprite becomes a GPU quad with a depth that
// depends on what it is and where it is, and the scene is drawn once per eye.
//
// Depth z: -1 = the scenery at the far end, 0 = the screen surface, +1 = right in front of the
// player. The pet lives at 0, and everything that can touch it reaches 0 at the pet's height, so
// what looks like a hit is a hit.
#pragma once
#include "game.h"

namespace stereo {

enum Fx {
    FX_RELIEF = 1 << 0,       // scenery bent over its depth map
    FX_SHADOWS = 1 << 1,      // sprites cast a shadow on the scenery
    FX_PERSPECTIVE = 1 << 2,  // near things are bigger, far ones smaller
    FX_LETTERS = 1 << 3,      // logos and messages are solid blocks
    FX_DEBRIS = 1 << 4,       // explosions throw sparks out of the screen
    FX_WEATHER = 1 << 5,      // snow, dust and sparkles through the whole depth
    FX_LOOK = 1 << 6,         // the layers slide as the pet moves
    FX_IMPACT = 1 << 7,       // hits jolt the scene, power-ups and victories bring the pet out
    FX_DIVE = 1 << 8,         // attacking enemies come out of the screen on their way down
    FX_COUNT = 9,
    FX_ALL = (1 << FX_COUNT) - 1,
};

struct Config {
    bool on = true;
    int depth = 6;  // 0..10: how far things go into the screen
    int pop = 6;    // 0..10: how far they come out of it
    int fx = FX_ALL;
};
extern Config cfg;

struct View { float x, y, w, h; };  // part of the 800-wide frame that fills the top screen

void Init();
void Exit();
// after every game step (25 Hz): new explosions, hits, power-ups
void Step(const DrawList& list, JGame* game);
// Places everything for this video frame. strength = 3D slider (0..1); animate = false when paused.
void Compose(const DrawList& list, const View& view, float strength, bool animate);
void DrawEye(float eye);           // +1 = left, -1 = right, 0 = flat; draws on the current scene
float Shift(float z, float eye);   // horizontal shift in top-screen pixels of something at depth z
const DrawList& DemoList(bool step);  // scene shown on the 3D settings page
void DemoReset();

}  // namespace stereo
