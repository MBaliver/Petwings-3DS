// Stereoscopic 3D: see stereo.h
#include <3ds.h>
#include <citro3d.h>
#include <citro2d.h>
#include <algorithm>
#include <cmath>
#include <cstring>
#include <map>
#include <memory>
#include <tuple>
#include <vector>
#include "stereo.h"
#include "relief.h"

namespace stereo {

Config cfg;

namespace {

constexpr float SCR_W = 400, SCR_H = 240;
constexpr int FRAME_W = 800;
// Largest shift per eye, in screen pixels, with DEPTH / POP-OUT at 10 and the 3D slider at the top.
constexpr float MAX_FAR = 11.0f, MAX_NEAR = 14.0f;

bool Has(int bit) { return (cfg.fx & bit) != 0; }
float Clamp(float v, float a, float b) { return v < a ? a : v > b ? b : v; }
float Smooth(float t) { t = Clamp(t, 0, 1); return t * t * (3 - 2 * t); }

u32 g_seed = 2463534242u;  // own generator: the game's random sequence must not change
float Rand01() {
    g_seed ^= g_seed << 13; g_seed ^= g_seed >> 17; g_seed ^= g_seed << 5;
    return (g_seed & 0xFFFFFF) / 16777216.0f;
}
float Rand(float a, float b) { return a + (b - a) * Rand01(); }

// ----------------------------------------------------------------------- textures
// One texture per game bitmap, made the first time it is drawn. Bitmaps taller than the GPU's
// 1024 lines (a column of tall frames) get one texture per frame.
struct Texture {
    C3D_Tex tex;
    int w = 0, h = 0;
    bool ok = false;
    float U(float x) const { return x / tex.width; }
    float V(float y) const { return 1.0f - y / tex.height; }
};
std::map<std::tuple<const Image*, bool, int>, std::unique_ptr<Texture>> g_tex;
C3D_Tex g_dotTex;
bool g_dotOk = false;

int Pow2(int v) { int p = 8; while (p < v) p <<= 1; return p; }
u32 Morton(int x, int y) {
    return (x & 1) | (y & 1) << 1 | (x & 2) << 1 | (y & 2) << 2 | (x & 4) << 2 | (y & 4) << 3;
}

const Texture* GetTexture(const Image* img, bool trans, int frame, int frameH) {
    const bool split = img->h > 1024;
    auto key = std::make_tuple(img, trans, split ? frame : 0);
    auto it = g_tex.find(key);
    if (it != g_tex.end()) return it->second->ok ? it->second.get() : nullptr;
    auto t = std::make_unique<Texture>();
    const int y0 = split ? frame * frameH : 0;
    const int w = img->w, h = split ? std::min(frameH, img->h - y0) : img->h;
    t->w = w; t->h = h;
    if (w > 0 && h > 0 && w <= 1024 && h <= 1024 && C3D_TexInit(&t->tex, Pow2(w), Pow2(h), GPU_RGBA5551)) {
        t->ok = true;
        C3D_TexSetFilter(&t->tex, GPU_LINEAR, GPU_LINEAR);
        C3D_TexSetWrap(&t->tex, GPU_CLAMP_TO_EDGE, GPU_CLAMP_TO_EDGE);
        const uint8_t* pal = GetPalette();
        u16 lut[256];
        for (int i = 0; i < 256; i++)
            lut[i] = (u16)((pal[i * 3] >> 3) << 11 | (pal[i * 3 + 1] >> 3) << 6 | (pal[i * 3 + 2] >> 3) << 1);
        const uint8_t key8 = img->px[0];
        u16* out = (u16*)t->tex.data;
        memset(out, 0, t->tex.size);
        const int tw = t->tex.width;
        for (int y = 0; y < h; y++) {
            const uint8_t* src = &img->px[(size_t)(y + y0) * w];
            u16* row = out + (size_t)(y >> 3) * (tw >> 3) * 64;
            for (int x = 0; x < w; x++) {
                u16 v;
                if (!trans || src[x] != key8) {
                    v = lut[src[x]] | 1;
                } else {
                    // transparent: keep a neighbour's colour, so filtered edges don't get a fringe
                    uint8_t c = key8;
                    if (x > 0 && src[x - 1] != key8) c = src[x - 1];
                    else if (x + 1 < w && src[x + 1] != key8) c = src[x + 1];
                    else if (y > 0 && src[x - w] != key8) c = src[x - w];
                    else if (y + 1 < h && src[x + w] != key8) c = src[x + w];
                    v = c == key8 ? 0 : lut[c];
                }
                row[(x >> 3) * 64 + Morton(x & 7, y & 7)] = v;
            }
        }
        if (!trans) {  // repeat the last column and row past the edge: filtering reads them
            auto at = [&](int x, int y) -> u16& { return out[(size_t)(y >> 3) * (tw >> 3) * 64 + (x >> 3) * 64 + Morton(x & 7, y & 7)]; };
            if (w < tw) for (int y = 0; y < h; y++) at(w, y) = at(w - 1, y);
            if (h < t->tex.height) for (int x = 0; x < std::min(w + 1, tw); x++) at(x, h) = at(x, h - 1);
        }
        C3D_TexFlush(&t->tex);
    }
    const Texture* r = t->ok ? t.get() : nullptr;
    g_tex[key] = std::move(t);
    return r;
}

// soft round dot for sparks, snow and dust
void MakeDot() {
    g_dotOk = C3D_TexInit(&g_dotTex, 32, 32, GPU_RGBA8);
    if (!g_dotOk) return;
    C3D_TexSetFilter(&g_dotTex, GPU_LINEAR, GPU_LINEAR);
    u32* out = (u32*)g_dotTex.data;
    for (int y = 0; y < 32; y++)
        for (int x = 0; x < 32; x++) {
            float r = hypotf(x - 15.5f, y - 15.5f) / 15.0f;
            u32 a = (u32)(255 * Smooth((1.0f - r) * 1.7f));
            out[(y >> 3) * 4 * 64 + (x >> 3) * 64 + Morton(x & 7, y & 7)] = 0xFFFFFF00u | a;
        }
    C3D_TexFlush(&g_dotTex);
}
const Tex3DS_SubTexture DOT_SUB = {32, 32, 0.0f, 1.0f, 1.0f, 0.0f};

// ----------------------------------------------------------------------- state
struct Item {
    const C3D_Tex* tex;
    Tex3DS_SubTexture sub;
    float z, order;       // depth, and drawing order (the depth too, except for shadows)
    float x, y, w, h;     // centre and size on the screen, before the eye's shift
    float alpha, blend;
    u32 tint;
    int blocks;           // > 1: solid letters, drawn as that many slices from back to front
};
std::vector<Item> g_items;

struct Spark { float x, y, z, vx, vy, vz, life, size; u32 color; bool alive; };
Spark g_sparks[96];
struct Flake { float x, y, z, phase; };
Flake g_flakes[56];

float g_strength = 0, g_jolt = 0, g_petOut = 0, g_petOutTarget = 0, g_look = 0, g_lookTarget = 0;
float g_time = 0;  // seconds of animation
int g_lastLife = -1, g_lastFire = -1;
bool g_lastBossDead = false;
float g_bossZ = 0, g_bossY = 0;
int g_bossHold = 0;  // steps left in which explosions still belong to the boss

// the frame being drawn
const DrawList* g_scene = nullptr;
View g_view;
float g_k = 1, g_ox = 0;   // screen pixels per field pixel; the field's left edge in the frame
float g_petY = 0;
const Relief* g_relief = nullptr;

float Px(float x) { return (x + g_ox - g_view.x) * g_k; }
float Py(float y) { return (y - g_view.y) * g_k; }

float JoltZ() { return g_jolt * cosf(g_time * 38.0f) * 0.4f; }

// Depth of the play field at height y: far at the top, 0 at the pet's row, out of the screen below it.
float FieldZ(float y) {
    float t = y / g_petY;
    if (t < 1) return -0.62f * (1 - std::max(0.0f, t));
    return std::min(0.9f, (y - g_petY) / std::max(20.0f, g_scene->fieldH - g_petY) * 0.8f);
}
float BossZ(float y) {
    float t = y / g_petY;
    if (t >= 1) return FieldZ(y);
    t = std::max(0.0f, t);
    return -0.6f * (1 - Smooth(t * 4)) + 0.40f * sinf((float)M_PI * t);
}

// ----------------------------------------------------------------------- scenery
constexpr int EXTRA = 4;  // mirrored columns on each side of a 640-wide picture

const Relief* FindRelief(const Image* img) {
    static std::map<const Image*, const Relief*> found;
    auto it = found.find(img);
    if (it != found.end()) return it->second;
    const Relief* r = nullptr;
    for (const Relief& k : RELIEFS) if (GetImage(k.image) == img) r = &k;
    return found[img] = r;
}

float ReliefZ(int col, int row) {
    if (!g_relief || !Has(FX_RELIEF)) return -1.0f;
    if (col < 0) col = -col;
    if (col > RELIEF_COLS) col = 2 * RELIEF_COLS - col;
    return -1.0f + 0.55f * g_relief->d[row][col] / 255.0f;
}

// depth of the scenery behind a point of the field (shadows lie on it)
float SceneryZ(float x, float y) {
    const Backdrop& b = g_scene->backdrop;
    if (!Has(FX_RELIEF)) return -1.0f;
    if (b.type == Backdrop::TILES) return -1.0f + 0.5f * Clamp(y / g_scene->fieldH, 0, 1);
    if (b.type != Backdrop::IMAGE || !b.img || !g_relief) return -1.0f;
    float u = (x - (g_scene->fieldW - b.img->w) / 2.0f) / b.img->w * RELIEF_COLS;
    float v = Clamp((y - b.y) / b.img->h * RELIEF_ROWS, 0, RELIEF_ROWS - 0.001f);
    u = Clamp(u, -EXTRA, RELIEF_COLS + EXTRA - 0.001f);
    int c = (int)floorf(u), r = (int)v;
    float fu = u - c, fv = v - r;
    float a = ReliefZ(c, r) * (1 - fu) + ReliefZ(c + 1, r) * fu;
    float d = ReliefZ(c, r + 1) * (1 - fu) + ReliefZ(c + 1, r + 1) * fu;
    return a * (1 - fv) + d * fv;
}

// shift of a layer as the pet moves (motion parallax), in screen pixels
float Look(float z, float amount) { return Has(FX_LOOK) ? -g_look * z * amount * g_k * g_strength : 0; }
constexpr float LOOK_SCENERY = 26, LOOK_THINGS = 9;

void DrawPicture(const Backdrop& b, float eye) {
    const Texture* t = GetTexture(b.img, false, 0, b.img->h);
    if (!t) return;
    const float x0 = (g_scene->fieldW - b.img->w) / 2.0f, cw = (float)b.img->w / RELIEF_COLS;
    const bool bent = g_relief && Has(FX_RELIEF);
    const int rows = bent ? RELIEF_ROWS : 1, step = bent ? 1 : RELIEF_ROWS;
    const float ch = (float)b.img->h / rows;
    const float jolt = JoltZ();
    float xs[RELIEF_COLS + 2 * EXTRA + 1];
    for (int r = 0; r < rows; r++) {
        const float y0 = Py(b.y + r * ch), y1 = Py(b.y + (r + 1) * ch);
        if (y1 <= 0 || y0 >= SCR_H) continue;
        for (int c = -EXTRA; c <= RELIEF_COLS + EXTRA; c++) {
            // the middle of the row decides: neighbouring rows differ by a fraction of a pixel
            float z = (ReliefZ(c, r * step) + ReliefZ(c, (r + 1) * step)) * 0.5f;
            xs[c + EXTRA] = Px(x0 + c * cw) + Look(z, LOOK_SCENERY) + Shift(z + jolt, eye);
        }
        for (int c = -EXTRA; c < RELIEF_COLS + EXTRA; c++) {
            const float a = xs[c + EXTRA], d = xs[c + EXTRA + 1];
            if (d <= a || d <= 0 || a >= SCR_W) continue;
            float u0 = c * cw, u1 = (c + 1) * cw;  // mirrored beyond the picture's edges
            if (c < 0) { u0 = -u0; u1 = -u1; }
            if (c >= RELIEF_COLS) { u0 = 2 * b.img->w - u0; u1 = 2 * b.img->w - u1; }
            Tex3DS_SubTexture s = {(u16)cw, (u16)ch, t->U(u0), t->V(r * ch), t->U(u1), t->V((r + 1) * ch)};
            C2D_DrawParams p = {{a, y0, d - a, y1 - y0}, {0, 0}, 0.5f, 0};
            C2D_DrawImage({const_cast<C3D_Tex*>(&t->tex), &s}, &p, nullptr);
        }
    }
}

// the menus' tiles: a floor that starts far away at the top and comes nearer towards the bottom
void DrawTiles(const Backdrop& b, float eye) {
    const Texture* t = GetTexture(b.img, false, 0, b.img->h);
    if (!t) return;
    const float tw = b.img->w, th = b.img->h, off = (float)(b.ticks % 80);
    const Tex3DS_SubTexture s = {(u16)tw, (u16)th, 0, t->V(0), t->U(tw), t->V(th)};
    const float zTop = -1.0f, zBottom = Has(FX_RELIEF) ? -0.5f : -1.0f, jolt = JoltZ();
    const float sTop = Shift(zTop + jolt, eye), sBottom = Shift(zBottom + jolt, eye);
    C3D_Mtx keep;
    C2D_ViewSave(&keep);
    C2D_ViewTranslate(sTop, 0);
    C2D_ViewShear((sBottom - sTop) / SCR_H, 0);
    for (float y = -off; y < g_scene->fieldH; y += th)
        for (float x = -off - 2 * tw; x < g_scene->fieldW + 2 * tw; x += tw) {  // the frame can be 80 wider on each side
            C2D_DrawParams p = {{Px(x), Py(y), tw * g_k, th * g_k}, {0, 0}, 0.5f, 0};
            C2D_DrawImage({const_cast<C3D_Tex*>(&t->tex), &s}, &p, nullptr);
        }
    C2D_ViewRestore(&keep);
}

// ----------------------------------------------------------------------- things
float Size(float z) { return Has(FX_PERSPECTIVE) ? 1.0f + 0.28f * z * g_strength : 1.0f; }

// A sprite of the list at depth z, scaled around (px, py) in field coordinates.
void AddSprite(const DrawCmd& c, float z, float px, float py, float scale, int blocks) {
    const Texture* t = GetTexture(c.img, c.trans, c.frame, c.h);
    if (!t) return;
    const float top = c.img->h > 1024 ? 0.0f : (float)c.frame * c.h;
    if (top + c.h > t->h) return;
    scale *= Size(z);
    const float fx = c.x + c.w / 2.0f, fy = c.y + c.h / 2.0f;
    Item it = {};
    it.tex = &t->tex;
    it.sub = {(u16)c.w, (u16)c.h, 0, t->V(top), t->U(c.w), t->V(top + c.h)};
    it.z = it.order = z;
    it.x = Px(px + (fx - px) * scale) + Look(z, LOOK_THINGS);
    it.y = Py(py + (fy - py) * scale);
    it.w = c.w * g_k * scale;
    it.h = c.h * g_k * scale;
    it.alpha = 1;
    it.blocks = Has(FX_LETTERS) ? blocks : 1;
    if (it.x + it.w < -60 || it.x - it.w > SCR_W + 60 || it.y + it.h < 0 || it.y - it.h > SCR_H) return;
    g_items.push_back(it);
}

void AddShadow(const DrawCmd& c) {
    if (!Has(FX_SHADOWS)) return;
    const float cx = c.x + c.w / 2.0f + 16, cy = c.y + c.h / 2.0f + 26;
    if (cy > g_scene->fieldH + c.h) return;
    const float z = SceneryZ(cx, cy);
    const size_t n = g_items.size();
    AddSprite(c, z, c.x + c.w / 2.0f, c.y + c.h / 2.0f, 1.0f, 1);
    if (g_items.size() == n) return;
    Item& it = g_items.back();
    it.x = Px(cx) + Look(z, LOOK_SCENERY);
    it.y = Py(cy);
    it.order = -2;  // right over the scenery, under everything else
    it.tint = C2D_Color32(0, 0, 16, 255);
    it.blend = 1;
    it.alpha = 0.42f * std::min(1.0f, g_strength * 4);  // fades in with the slider
}

void AddDot(float x, float y, float z, float size, float alpha, u32 color) {
    if (!g_dotOk || alpha <= 0.01f || x < -40 || x > SCR_W + 40 || y < -20 || y > SCR_H + 20) return;
    Item it = {};
    it.tex = &g_dotTex;
    it.sub = DOT_SUB;
    it.z = it.order = z; it.x = x; it.y = y; it.w = it.h = size;
    it.alpha = alpha; it.blend = 1; it.tint = color; it.blocks = 1;
    g_items.push_back(it);
}

void Throw(float x, float y, float z, int count, float speed, u32 color, float size) {
    for (Spark& s : g_sparks) {
        if (count <= 0) return;
        if (s.alive) continue;
        float a = Rand(0, 2 * (float)M_PI), v = Rand(0.35f, 1.0f) * speed;
        s = {x, y, z, cosf(a) * v, sinf(a) * v - 0.5f, Rand(0.012f, 0.034f), 1.0f, size * Rand(0.6f, 1.2f), color, true};
        count--;
    }
}

void AddSparks(bool animate) {
    for (Spark& s : g_sparks) {
        if (!s.alive) continue;
        if (animate) {
            s.x += s.vx; s.y += s.vy; s.z += s.vz;
            s.vy += 0.05f;
            s.life -= 0.018f;
            if (s.life <= 0 || s.z > 1.3f) { s.alive = false; continue; }
        }
        // they grow as they come closer, more than the sprites do
        float grow = 1.0f + 0.9f * std::max(0.0f, s.z);
        AddDot(Px(s.x), Py(s.y), s.z, s.size * grow, std::min(1.0f, s.life * 2.2f), s.color);
    }
}

void AddWeather(bool animate) {
    const Backdrop& b = g_scene->backdrop;
    if (b.type != Backdrop::TILES && b.type != Backdrop::IMAGE) return;
    const int kind = b.type == Backdrop::TILES ? 0 : g_relief ? g_relief->image : 0;
    for (Flake& f : g_flakes) {
        const float near = 1 + f.z;  // 0.1 .. 1.9
        float size = 1.6f + 1.7f * near, alpha = f.z > 0.4f ? 0.45f : 0.75f, vx, vy;
        u32 color = C2D_Color32(255, 255, 255, 255);
        switch (kind) {
        case 127:  // snow
            vx = sinf(g_time * 1.3f + f.phase) * 0.35f - 0.2f * near;
            vy = 0.35f + 0.55f * near;
            size *= 1.2f;
            break;
        case 110: case 133:  // dust in the wind
            vx = 0.35f + 0.75f * near;
            vy = sinf(g_time * 0.9f + f.phase) * 0.18f;
            color = C2D_Color32(255, 236, 190, 255);
            alpha *= 0.6f;
            break;
        case 296:  // embers
            vx = 0.10f * near;
            vy = 0.25f + 0.9f * near;
            color = C2D_Color32(255, 190, 120, 255);
            break;
        default:  // sparkles
            vx = sinf(g_time * 0.8f + f.phase) * 0.15f;
            vy = -0.15f - 0.30f * near;
            alpha *= 0.45f + 0.45f * sinf(g_time * 2.6f + f.phase * 3);
            break;
        }
        if (animate) {
            f.x += vx; f.y += vy;
            if (f.x < -20) f.x += SCR_W + 40;
            if (f.x > SCR_W + 20) f.x -= SCR_W + 40;
            if (f.y < -12) f.y += SCR_H + 24;
            if (f.y > SCR_H + 12) f.y -= SCR_H + 24;
        }
        AddDot(f.x + Look(f.z, LOOK_SCENERY), f.y, f.z, size, alpha * std::min(1.0f, g_strength * 4), color);
    }
}

}  // namespace

// ----------------------------------------------------------------------- interface
void Init() {
    MakeDot();
    g_items.reserve(512);
    for (Flake& f : g_flakes) f = {Rand(0, SCR_W), Rand(0, SCR_H), Rand(-0.9f, 0.9f), Rand(0, 6.28f)};
}

void Exit() {
    for (auto& t : g_tex) if (t.second->ok) C3D_TexDelete(&t.second->tex);
    g_tex.clear();
    if (g_dotOk) C3D_TexDelete(&g_dotTex);
}

float Shift(float z, float eye) {
    return eye * g_strength * (z < 0 ? z * MAX_FAR * cfg.depth : z * MAX_NEAR * cfg.pop) / 10.0f;
}

void Step(const DrawList& list, JGame* game) {
    g_scene = &list;
    float petX = 0;
    bool pet = false;
    const DrawCmd* boss = nullptr;
    for (const DrawCmd& c : list.cmds) {
        if (c.layer == LAYER_PET) { pet = true; petX = c.x + c.w / 2.0f; g_petY = c.y + c.h / 2.0f; }
        if (c.layer == LAYER_BOSS && (!boss || c.w * c.h > boss->w * boss->h)) boss = &c;
    }
    if (g_petY <= 0) g_petY = list.fieldH * 0.85f;
    if (boss) { g_bossY = boss->y + boss->h / 2.0f; g_bossZ = BossZ(g_bossY); g_bossHold = 100; }
    else if (g_bossHold > 0) g_bossHold--;
    if (pet) g_lookTarget = Clamp((petX - list.fieldW / 2.0f) / (list.fieldW / 2.0f), -1, 1);

    if (Has(FX_DEBRIS)) {
        for (const DrawCmd& c : list.cmds) {
            // a big explosion shows its second frame exactly once, on the step it appears
            if (c.layer != LAYER_EXPLOSION || c.frames != 9 || c.frame != 1) continue;
            const float x = c.x + c.w / 2.0f, y = c.y + c.h / 2.0f;
            const float z = g_bossHold ? g_bossZ : FieldZ(y);
            const int n = g_bossHold ? 2 : 6;
            Throw(x, y, z, n / 2, 2.6f, C2D_Color32(255, 214, 90, 255), 7);
            Throw(x, y, z, n - n / 2, 2.0f, C2D_Color32(255, 128, 40, 255), 9);
        }
    }

    g_petOutTarget = 0;
    if (!game || !game->myChara) { g_lastLife = g_lastFire = -1; g_lastBossDead = false; return; }
    JMyChara* me = game->myChara;
    if (Has(FX_IMPACT)) {
        if (g_lastLife >= 0 && me->life < g_lastLife) g_jolt = 1.0f;
        if (g_lastFire >= 0 && me->fireLevel > g_lastFire)
            Throw((float)me->GetCenterX(), (float)me->GetCenterY(), 0.1f, 20, 3.4f, C2D_Color32(255, 250, 190, 255), 6);
        const bool bossDead = game->bossChara && game->bossChara->Dead();
        if (bossDead && !g_lastBossDead) g_jolt = 1.4f;
        g_lastBossDead = bossDead;
        if (game->procType == JGame::CLEARED || game->procType == JGame::CLEARED_FADEOUT) g_petOutTarget = 0.95f;
        else if (game->procType == JGame::EVENT && game->powerUpProc->eventType == JEventProcess::POWERUP) g_petOutTarget = 0.35f;
    }
    g_lastLife = me->life;
    g_lastFire = me->fireLevel;
}

void Compose(const DrawList& list, const View& view, float strength, bool animate) {
    g_scene = &list;
    g_view = view;
    g_strength = strength;
    g_k = SCR_W / view.w;
    g_ox = (FRAME_W - list.fieldW) / 2.0f;
    g_relief = list.backdrop.type == Backdrop::IMAGE && list.backdrop.img ? FindRelief(list.backdrop.img) : nullptr;
    if (g_petY <= 0) g_petY = list.fieldH * 0.85f;
    if (animate) {
        g_time += 1.0f / 60;
        g_jolt = g_jolt < 0.02f ? 0 : g_jolt * 0.92f;
        g_petOut += (g_petOutTarget - g_petOut) * 0.045f;
        g_look += (g_lookTarget - g_look) * 0.10f;
    }

    g_items.clear();
    const DrawCmd* boss = nullptr;
    for (const DrawCmd& c : list.cmds)
        if (c.layer == LAYER_BOSS && (!boss || c.w * c.h > boss->w * boss->h)) boss = &c;
    const float bx = boss ? boss->x + boss->w / 2.0f : 0, by = boss ? boss->y + boss->h / 2.0f : 0;
    const float bz = boss ? BossZ(by) + 0.04f * sinf(g_time * 2) : 0;

    for (const DrawCmd& c : list.cmds) {
        if (c.kind != DrawCmd::SPRITE || c.layer == LAYER_BACKDROP) continue;
        const float x = c.x + c.w / 2.0f, y = c.y + c.h / 2.0f, t = Clamp(y / g_petY, 0, 1);
        float px = x, py = y, z = 0, scale = 1;
        int blocks = 1;
        switch (c.layer) {
        case LAYER_BULLET_BACK:
        case LAYER_BULLET:
            z = FieldZ(y);
            if (boss && y > by && y < g_petY) {  // straight from the boss to the pet's row
                z = bz * (1 - (y - by) / std::max(1.0f, g_petY - by));
            } else if (boss && y <= by) {
                z = bz;
            }
            z += c.layer == LAYER_BULLET ? 0.05f : -0.03f;
            break;
        case LAYER_ENEMY:
            z = FieldZ(y);
            if (Has(FX_DIVE)) z += c.arg * 1.05f * sinf((float)M_PI * t);
            AddShadow(c);
            break;
        case LAYER_BOSS:  // the parts keep together: one depth, one centre, small steps between them
            z = bz + 0.035f * c.seq;
            px = bx; py = by;
            AddShadow(c);
            break;
        case LAYER_FIRE: z = FieldZ(y) + 0.01f; break;
        case LAYER_POTION:
            z = FieldZ(y) + 0.45f * sinf((float)M_PI * t);
            AddShadow(c);
            break;
        case LAYER_PET:
            z = 0.02f + g_petOut;
            AddShadow(c);
            break;
        case LAYER_EXPLOSION: {
            const float grow = c.frames > 1 ? (float)c.frame / (c.frames - 1) : 0;
            z = (g_bossHold ? g_bossZ + 0.1f : FieldZ(y)) + 0.45f * grow;
            break;
        }
        case LAYER_TEXT: z = 0.80f; blocks = 6; break;
        case LAYER_HERO: z = 0.45f; break;
        case LAYER_HUD: z = 0.10f; break;
        case LAYER_INTRO:  // the logo flies in from the back
            z = -1.0f + 1.45f * Smooth(c.arg / 60.0f);
            scale = 0.35f + 0.65f * Smooth(c.arg / 60.0f);
            break;
        case LAYER_LOGO: z = 0.50f + 0.08f * sinf(g_time * 1.6f); blocks = 6; break;
        case LAYER_WINGS: z = -0.10f + 0.12f * sinf(g_time * 1.6f + 1); AddShadow(c); break;
        case LAYER_FLYBY: z = 0.22f + 0.72f * sinf(g_time * 0.9f); AddShadow(c); break;  // around the logo
        case LAYER_PICTURE: z = -0.35f; break;
        case LAYER_ROW:  // a slow wave down the table
            z = 0.12f + 0.14f * sinf(g_time * 1.8f - c.arg * 0.7f);
            scale = 1.0f / Size(z);  // always half size: the rows' 1-pixel dither shows moire at any other
            break;
        case LAYER_PANEL: z = -0.15f; break;
        case LAYER_INPUT: z = 0.30f; break;
        default: z = 0.15f; break;
        }
        AddSprite(c, z, px, py, scale, blocks);
    }
    if (Has(FX_DEBRIS) || Has(FX_IMPACT)) AddSparks(animate);
    if (Has(FX_WEATHER)) AddWeather(animate);
    // painter's order by depth: something in front never disappears behind something further away
    std::stable_sort(g_items.begin(), g_items.end(), [](const Item& a, const Item& b) { return a.order < b.order; });
}

void DrawEye(float eye) {
    const Backdrop& b = g_scene->backdrop;
    if (b.type == Backdrop::IMAGE && b.img) DrawPicture(b, eye);
    else if (b.type == Backdrop::TILES && b.img) DrawTiles(b, eye);
    else if (b.type == Backdrop::FILL) {
        const uint8_t* c = GetPalette() + b.color * 3;
        C2D_DrawRectSolid(0, 0, 0.5f, SCR_W, SCR_H, C2D_Color32(c[0], c[1], c[2], 255));
    }
    const float jolt = JoltZ();
    for (const Item& it : g_items) {
        const C2D_Image img = {const_cast<C3D_Tex*>(it.tex), &it.sub};
        const float z = it.z;
        C2D_DrawParams p = {{0, it.y, it.w, it.h}, {it.w / 2, it.h / 2}, 0.5f, 0};
        C2D_ImageTint tint;
        for (int k = it.blocks - 1; k > 0; k--) {  // the block's body, from its back to its face
            C2D_PlainImageTint(&tint, C2D_Color32(24, 16, 60, 255), 0.72f);
            const float zk = z - 0.30f * k / (it.blocks - 1);
            const float sk = Size(zk) / Size(z);
            p.pos.x = it.x + Shift(zk + jolt, eye);
            p.pos.y = it.y + 0.5f * k;
            p.pos.w = it.w * sk; p.pos.h = it.h * sk;
            p.center = {p.pos.w / 2, p.pos.h / 2};
            C2D_DrawImage(img, &p, &tint);
        }
        p.pos = {it.x + Shift(z + jolt, eye), it.y, it.w, it.h};
        p.center = {it.w / 2, it.h / 2};
        if (it.blend > 0 || it.alpha < 1) {
            C2D_PlainImageTint(&tint, (it.tint & 0x00FFFFFF) | (u32)(it.alpha * 255) << 24, it.blend);
            C2D_DrawImage(img, &p, &tint);
        } else {
            C2D_DrawImage(img, &p, nullptr);
        }
    }
    // the curtains that open and close every screen
    if (g_scene->fadeBand > 0) {
        const float top = Py((float)g_scene->fadeBand), bottom = Py((float)(g_scene->fieldH - g_scene->fadeBand));
        const u32 black = C2D_Color32(0, 0, 0, 255);
        if (top > 0) C2D_DrawRectSolid(0, 0, 0.5f, SCR_W, top, black);
        if (bottom < SCR_H) C2D_DrawRectSolid(0, bottom, 0.5f, SCR_W, SCR_H - bottom, black);
    }
}

// ----------------------------------------------------------------------- demo scene
// Shown while the 3D settings are open from OPTIONS: a bit of everything, over the three episodes.
namespace {
DrawList g_demo;
int g_demoStep = 0;

void DemoSprite(DrawLayer layer, int res, int frames, int frame, float cx, float cy, float arg = 0) {
    DrawCmd c;
    c.layer = layer;
    c.arg = arg;
    c.img = GetImage(res);
    c.w = c.img->w; c.h = c.img->h / frames;
    c.x = (int)(cx - c.w / 2); c.y = (int)(cy - c.h / 2);
    c.frame = frame; c.frames = frames;
    g_demo.cmds.push_back(c);
}
}  // namespace

void DemoReset() {
    g_demoStep = 0;
    g_petY = 0;
    g_bossHold = 0;
    for (Spark& s : g_sparks) s.alive = false;
}

const DrawList& DemoList(bool step) {
    if (!step && !g_demo.cmds.empty()) return g_demo;
    static const int scenery[3] = {110, 127, 133}, enemies[3] = {0x76, 0x7a, 0x78};
    constexpr int W = 667, H = 400, PET_Y = 362, SCENE = 200;  // SCENE: steps per episode (8 s)
    const int n = g_demoStep++, s = n % SCENE, ep = (n / SCENE) % 3;
    const float t = n / 25.0f;
    g_demo.cmds.clear();
    g_demo.fieldW = W; g_demo.fieldH = H;
    g_demo.backdrop = Backdrop();
    g_demo.backdrop.type = Backdrop::IMAGE;
    g_demo.backdrop.img = GetImage(scenery[ep]);
    g_demo.backdrop.y = H - g_demo.backdrop.img->h;
    g_demo.fadeBand = s < 10 ? (10 - s) * H / 20 : s >= SCENE - 10 ? (s - SCENE + 11) * H / 20 : 0;

    const float petX = W / 2.0f + 210 * sinf(t * 0.9f);
    const int flap = (n / 5) % 2;
    for (int k = 0; k < 14; k++) {
        const float x = 130 + (k % 7) * 66 + 26 * sinf(t * 1.4f), y = 62 + (k / 7) * 62;
        // three of them dive, one after the other; one is shot down on the way
        const int start = k == 8 ? 25 : k == 5 ? 70 : k == 10 ? 115 : -1;
        const int d = start >= 0 ? s - start : -1;
        if (d < 0) { DemoSprite(LAYER_ENEMY, enemies[ep], 2, flap, x, y); continue; }
        const float dy = y + d * 6.2f, dx = x + 90 * sinf(d * 0.07f) * (k == 5 ? -1 : 1);
        if (k == 10 && d >= 24) {
            const int f = d - 23;  // the explosion's first drawn frame is 1
            if (f < 9) DemoSprite(LAYER_EXPLOSION, 0x80, 9, f, x + 90 * sinf(24 * 0.07f), y + 24 * 6.2f);
            const float py = y + 24 * 6.2f + (d - 24) * 4;
            if (py < H) DemoSprite(LAYER_POTION, 0x86, 1, 0, x + 90 * sinf(24 * 0.07f), py);
        } else if (dy < H + 60) {
            DemoSprite(LAYER_ENEMY, enemies[ep], 2, flap, dx, dy, std::min(1.0f, d / 20.0f));
        }
    }
    for (int k = 0; k < 3; k++) {
        const int d = (n + k * 21) % 63;
        DemoSprite(LAYER_BULLET, 0x7e, 2, n % 2, 180 + k * 150 + (k - 1) * d * 1.2f, 90 + d * 6.0f);
    }
    for (int k = 0; k < 3; k++) {
        const float y = PET_Y - 20 - ((n + k * 6) % 18) * 20.0f;
        DemoSprite(LAYER_FIRE, 0x7d, 2, n % 2, petX, y);
    }
    DemoSprite(LAYER_PET, 0x74, 4, (n / 3) % 4, petX, PET_Y);
    if (s > 140 && s < 186) DemoSprite(LAYER_TEXT, 0xa0, 1, 0, W / 2.0f, 190);
    Step(g_demo, nullptr);
    return g_demo;
}

}  // namespace stereo
