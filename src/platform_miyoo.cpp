// Miyoo Mini / Mini Plus platform layer for PetWings (Onion / RedOnion, SDL 1.2).
//
// The game's original 640x480 screen is exactly the Mini Plus panel, so the play field is copied
// 1:1 with no scaling. The panel is mounted upside down and the console's SDL 1.2 writes a software
// frame as is, so the copy turns it by 180 degrees (ROTATE_180). The same file also builds on a PC with sdl12-compat (miyoo/build.sh host) to try it without the console.
#include <SDL.h>
#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <string>
#include <sys/stat.h>
#include <vector>
#include "game.h"

#define STB_VORBIS_HEADER_ONLY
#include "../third_party/stb_vorbis.c"

namespace {

constexpr int SCR_W = 640, SCR_H = 480;
#ifdef __arm__
constexpr bool ROTATE_180 = true;
#else
constexpr bool ROTATE_180 = false;  // PC test build
#endif

// ======================================================================= state
Surface g_backBuffer;
Surface g_out;  // composed frame (play field + pause text)
uint8_t g_palette[256 * 3];
uint32_t g_rgb[256], g_rgbDim[256];
VideoConfig g_config;
bool g_running = true;
bool g_paused = false;
bool g_frameDirty = true;

SDL_Surface* g_video = nullptr;   // the panel
SDL_Surface* g_screen = nullptr;  // 32-bit frame drawn by the CPU, copied to the panel by SDL

// buttons, in the order of the console's keyboard mapping (see ButtonFromKey)
enum : uint32_t {
    PAD_UP = 1 << 0, PAD_DOWN = 1 << 1, PAD_LEFT = 1 << 2, PAD_RIGHT = 1 << 3,
    PAD_A = 1 << 4, PAD_B = 1 << 5, PAD_X = 1 << 6, PAD_Y = 1 << 7,
    PAD_L = 1 << 8, PAD_R = 1 << 9, PAD_L2 = 1 << 10, PAD_R2 = 1 << 11,
    PAD_SELECT = 1 << 12, PAD_START = 1 << 13, PAD_MENU = 1 << 14,
};
uint32_t g_padHeld = 0, g_padLatch = 0;
uint32_t g_padConsumed = 0;  // used by the platform (pause, back): hidden from the game until released
struct LogicInput { uint32_t buttons = 0; int joyDir = -1; };
LogicInput g_cur, g_prev;

uint32_t ButtonFromKey(SDLKey k) {
    switch (k) {
    case SDLK_UP: return PAD_UP;
    case SDLK_DOWN: return PAD_DOWN;
    case SDLK_LEFT: return PAD_LEFT;
    case SDLK_RIGHT: return PAD_RIGHT;
    case SDLK_SPACE: return PAD_A;
    case SDLK_LCTRL: return PAD_B;
    case SDLK_LSHIFT: return PAD_X;
    case SDLK_LALT: return PAD_Y;
    case SDLK_e: return PAD_L;
    case SDLK_t: return PAD_R;
    case SDLK_TAB: return PAD_L2;
    case SDLK_BACKSPACE: return PAD_R2;
    case SDLK_RCTRL: return PAD_SELECT;
    case SDLK_RETURN: return PAD_START;
    case SDLK_ESCAPE: return PAD_MENU;
    default: return 0;
    }
}

std::string BaseDir() {
    const char* d = getenv("PETWINGS_HOME");
    return d && *d ? std::string(d) + "/" : "./";
}

}  // namespace

// ======================================================================= files & storage
std::string DataPath(const std::string& rel) {
    const char* d = getenv("PETWINGS_DATA");
    return (d && *d ? std::string(d) + "/" : BaseDir() + "data/") + rel;
}

bool FileExists(const std::string& path) {
    struct stat st;
    return stat(path.c_str(), &st) == 0;
}

bool LoadFile(const std::string& path, std::vector<uint8_t>& out) {
    out.clear();
    FILE* f = fopen(path.c_str(), "rb");
    if (!f) return false;
    fseek(f, 0, SEEK_END);
    long n = ftell(f);
    fseek(f, 0, SEEK_SET);
    if (n > 0) out.resize((size_t)n);
    size_t got = n > 0 ? fread(out.data(), 1, (size_t)n, f) : 0;
    fclose(f);
    out.resize(got);
    return got > 0;
}

std::string StorageLoad(const char* key) {
    std::vector<uint8_t> f;
    LoadFile(BaseDir() + "save/" + key + ".txt", f);
    return std::string(f.begin(), f.end());
}

void StorageSave(const char* key, const std::string& value) {
    if (getenv("PETWINGS_TEST")) return;  // automated runs never touch the real high scores
    const std::string dir = BaseDir() + "save", path = dir + "/" + key + ".txt", tmp = path + ".tmp";
    mkdir(dir.c_str(), 0777);
    FILE* f = fopen(tmp.c_str(), "wb");
    if (!f) return;
    bool ok = fwrite(value.data(), 1, value.size(), f) == value.size();
    ok = fclose(f) == 0 && ok;
    if (ok) rename(tmp.c_str(), path.c_str());  // a power cut never leaves a half-written file
}

// ======================================================================= video
Surface* DDGetBackBuffer() { return &g_backBuffer; }
int DDGetScreenWidth() { return g_backBuffer.w; }
const uint8_t* GetPalette() { return g_palette; }

void FillBufferRect(Surface* s, uint8_t c) { memset(s->px, c, (size_t)s->w * SCREEN_H); }

void FadeOut(Surface* s, int percent) {
    int p = std::max(0, std::min(100, percent));
    if (p == 100) { memset(s->px, 0, (size_t)s->w * SCREEN_H); NoteFadeBand(SCREEN_H / 2); return; }
    if (p < 1) return;
    int band = (int)((float)SCREEN_H * 0.5f * ((float)p / 100.0f));
    NoteFadeBand(band);
    memset(s->px, 0, (size_t)band * s->w);
    memset(s->px + (size_t)(SCREEN_H - band) * s->w, 0, (size_t)band * s->w);
}

uint8_t PaletteMatch(uint32_t rgb) {
    int r = (rgb >> 16) & 255, g = (rgb >> 8) & 255, b = rgb & 255, best = 0, bestD = 1 << 30;
    for (int i = 0; i < 256; i++) {
        int dr = g_palette[i * 3] - r, dg = g_palette[i * 3 + 1] - g, db = g_palette[i * 3 + 2] - b;
        int d = dr * dr + dg * dg + db * db;
        if (d < bestD) { bestD = d; best = i; }
    }
    return (uint8_t)best;
}

static bool LoadPalette() {
    std::vector<uint8_t> f;
    if (!LoadFile(DataPath("gfx/106.bmp"), f) || f.size() < 54 + 1024) return false;
    for (int i = 0; i < 256; i++) {
        uint8_t* c = &g_palette[i * 3];
        c[0] = f[54 + i * 4 + 2];
        c[1] = f[54 + i * 4 + 1];
        c[2] = f[54 + i * 4 + 0];
    }
    return true;
}

static void BuildColorTables() {
    for (int i = 0; i < 256; i++) {
        const uint8_t* c = &g_palette[i * 3];
        g_rgb[i] = SDL_MapRGB(g_screen->format, c[0], c[1], c[2]);
        g_rgbDim[i] = SDL_MapRGB(g_screen->format, c[0] * 2 / 5, c[1] * 2 / 5, c[2] * 2 / 5);
    }
}

// Draws the pause box on g_out and returns its height (it is centered).
static int DrawPauseText() {
    static JAscii* font = nullptr;
    if (!font) { font = new JAscii(); font->SetFontType(1); }
    font->SetSurface(&g_out);
    const std::string lines[] = {Tr("PAUSE_TITLE"), Tr("PAUSE_HINT")};
    const int gh = font->GlyphHeight(), h = gh * 2 + 44;
    const int y0 = (SCR_H - h) / 2;
    memset(&g_out.px[(size_t)y0 * SCR_W], PaletteMatch(0), (size_t)h * SCR_W);
    for (int i = 0; i < 2; i++)
        font->DrawText((SCR_W - font->TextWidth(lines[i].c_str())) / 2, y0 + 14 + i * (gh + 16), lines[i].c_str());
    return h;
}

static void RenderFrame() {
    if (!g_frameDirty) return;
    g_frameDirty = false;
    const Surface* src = &g_backBuffer;
    int textTop = SCR_H, textBottom = SCR_H;  // rows drawn at full brightness while paused
    if (g_paused) {
        memcpy(g_out.px, g_backBuffer.px, (size_t)SCR_W * SCR_H);
        const int h = DrawPauseText();
        src = &g_out;
        textTop = (SCR_H - h) / 2;
        textBottom = textTop + h;
    }
    if (SDL_MUSTLOCK(g_screen)) SDL_LockSurface(g_screen);
    for (int y = 0; y < SCR_H; y++) {
        const uint8_t* s = &src->px[(size_t)y * SCR_W];
        uint32_t* d = (uint32_t*)((uint8_t*)g_screen->pixels + (size_t)(ROTATE_180 ? SCR_H - 1 - y : y) * g_screen->pitch);
        const uint32_t* lut = g_paused && (y < textTop || y >= textBottom) ? g_rgbDim : g_rgb;
        if (ROTATE_180) {
            for (int x = 0; x < SCR_W; x++) d[SCR_W - 1 - x] = lut[s[x]];
        } else {
            for (int x = 0; x < SCR_W; x++) d[x] = lut[s[x]];
        }
    }
    if (SDL_MUSTLOCK(g_screen)) SDL_UnlockSurface(g_screen);
    SDL_BlitSurface(g_screen, nullptr, g_video, nullptr);
    SDL_Flip(g_video);
}

// ======================================================================= config
VideoConfig& GetConfig() { return g_config; }
bool PlatformHasFullscreenOption() { return false; }
bool PlatformFixedScreen() { return false; }       // the menus are drawn on the (only) screen
bool PlatformHasVideoOptions() { return false; }   // 640x480 panel: nothing to choose
bool PlatformHasHiResOption() { return false; }
bool PlatformHasStereoOptions() { return false; }
void PlatformOpenStereoOptions() {}
std::string PlatformStereoSummary() { return ""; }
bool PlatformHudOnTouchScreen() { return false; }
bool PlatformDevMenu() { return false; }
bool PlatformIsWeb() { return false; }
std::vector<std::string> ListLanguages() { return {"en"}; }
void PlatformSetupScreen(bool) {}
bool PlatformSetupLevel(bool) { return false; }
void ApplyPendingVideo() {}
void PlatformQuit() { g_running = false; }

static void LoadConfig() {
    const std::string s = StorageLoad("config");
    auto number = [&](const char* key, int def) {
        size_t p = s.find(key);
        if (p == std::string::npos) return def;
        return std::max(0, std::min(10, atoi(s.c_str() + p + strlen(key))));
    };
    g_config.musicVolume = number("music=", 10);
    g_config.sfxVolume = number("sfx=", 10);
}

void ConfigChanged() {
    StorageSave("config", "music=" + std::to_string(g_config.musicVolume) +
                          "\nsfx=" + std::to_string(g_config.sfxVolume) + "\n");
    g_frameDirty = true;
}

void PlatformRankingRefresh() {}
void PlatformRankingSubmit(const std::string&, long, int, int, bool) {}
RankingStatus PlatformRankingStatus() { return RANKING_LOCAL; }

// ======================================================================= pause / back
static bool NameEntryActive() { return !GetAppData()->keyCommandEnabled; }
static bool InGameplay() { return GetAppData()->gameState == IN_GAME && !NameEntryActive(); }

static void SetPaused(bool p) {
    if (g_paused == p) return;
    g_paused = p;
    GetAppData()->fFlippingPaused = p;
    g_frameDirty = true;
    if (p) PauseMidi(); else ResumeMidi();
}

static void BackToTitle() {
    GAMESTATE s = GetAppData()->gameState;
    if (s == IN_GAME || s == IN_RANKING || s == IN_CONTINUE || s == IN_ENDING || s == IN_OPTIONS) {
        StopMidi();
        GetAppData()->keyCommandEnabled = 1;
        GetAppData()->gameState = START_TITLE;
    }
}

// ======================================================================= input
static void ButtonDown(uint32_t b) {
    const GAMESTATE s = GetAppData()->gameState;
    g_padHeld |= b;
    bool used = true;
    if (g_paused) {
        // START or MENU resumes, SELECT leaves for the title
        if (b & (PAD_START | PAD_MENU)) SetPaused(false);
        else if (b & PAD_SELECT) { SetPaused(false); BackToTitle(); }
    } else if (b & PAD_MENU) {
        if (InGameplay()) SetPaused(true);
        else if (s == IN_TITLE || s == IN_LOGO) PlatformQuit();
        else BackToTitle();
    } else if ((b & PAD_START) && InGameplay()) {
        SetPaused(true);
    } else if ((b & PAD_B) && (s == IN_OPTIONS || s == IN_RANKING)) {
        BackToTitle();
    } else {
        used = false;
    }
    if (used) g_padConsumed |= b;
    else g_padLatch |= b;
}

static void HandleEvent(const SDL_Event& e) {
    switch (e.type) {
    case SDL_QUIT: g_running = false; break;
    case SDL_KEYDOWN:
        if (uint32_t b = ButtonFromKey(e.key.keysym.sym)) ButtonDown(b);
        break;
    case SDL_KEYUP:
        if (uint32_t b = ButtonFromKey(e.key.keysym.sym)) { g_padHeld &= ~b; g_padConsumed &= ~b; }
        break;
    default: break;
    }
}

static int JoyDir(uint32_t b) {
    // the game's 32-direction scheme: 0 = right, 8 = up, 16 = left, 24 = down
    bool r = b & PAD_RIGHT, l = b & PAD_LEFT, u = b & PAD_UP, d = b & PAD_DOWN;
    if (r && !l) return d ? 28 : u ? 4 : 0;
    if (l && !r) return d ? 20 : u ? 12 : 16;
    if (d && !u) return 24;
    if (u && !d) return 8;
    return -1;
}

void DIUpdateInputState() {
    // Presses are latched so taps shorter than a tick are not lost. Latches from frames where no
    // screen read the input (logo, fades, screen changes) are stale: drop them.
    static unsigned lastFrame = 0;
    static bool first = true;
    unsigned frame = GetAppData()->frameCount;
    bool stale = first || frame - lastFrame > 1;
    first = false;
    lastFrame = frame;
    if (stale) g_padLatch = 0;
    g_prev = g_cur;
    g_cur.buttons = (g_padHeld | g_padLatch) & ~g_padConsumed;
    g_cur.joyDir = JoyDir(g_cur.buttons);
    g_padLatch = 0;
    if (stale) g_prev = g_cur;
}

static bool Pressed(uint32_t mask) { return (g_cur.buttons & ~g_prev.buttons & mask) != 0; }

int DIGetKeyboardPressed(int dik) {
    if (dik == DIK_RETURN || dik == DIK_NUMPADENTER) return !NameEntryActive() && Pressed(PAD_START);
    return 0;
}
int DIGetKeyjoyDirectionX() { return -1; }  // no keyboard: the game falls back to the joystick

static int DirX(int d) {
    if (d == 0 || d == 4 || d == 28) return 0;
    if (d == 12 || d == 16 || d == 20) return 16;
    return -1;
}
int DIGetJoystickDirectionX(int which) { return DirX(which ? g_cur.joyDir : g_prev.joyDir); }
int DIGetJoystickDirectionPressed(int dir) { return g_prev.joyDir != dir && g_cur.joyDir == dir; }

int DIGetJoystickButtonPressed(int button) {
    switch (button) {
    case 0:  // in play every face and shoulder button shoots; in menus and name entry only A confirms
        if (!InGameplay()) return Pressed(PAD_A);
        for (uint32_t m : {PAD_A, PAD_B, PAD_X, PAD_Y, PAD_L, PAD_R, PAD_L2, PAD_R2})
            if (Pressed(m)) return 1;
        return 0;
    case 1: return Pressed(PAD_B);
    case 2: return Pressed(PAD_START);
    default: return 0;
    }
}
bool PlatformHasGamepad() { return true; }
void DIGetKeyboardBuffer(std::string& out) { out.clear(); }  // names are picked with the d-pad
void DIClearKeyboardBuffer() {}
void PlatformRequestTextEntry(int) {}

// ======================================================================= audio
namespace {
constexpr int AUDIO_RATE = 44100;
struct Voice { bool on = false; size_t pos = 0; };
struct SoundSlot { std::vector<int16_t> data; std::vector<Voice> voices; unsigned next = 0; };  // 22050 Hz mono
bool g_audioOk = false;
std::vector<SoundSlot> g_sounds;
std::vector<uint8_t> g_musicData[4];
stb_vorbis* g_music = nullptr;
uint32_t g_musicStep = 1 << 16;  // 16.16 source frames per output frame
uint32_t g_musicFrac = 0;
bool g_musicPaused = false;
constexpr int MUSIC_CHUNK = 1024;
int16_t g_chunk[MUSIC_CHUNK * 2];
int g_chunkLen = 0, g_chunkPos = 0;
int16_t g_s0[2], g_s1[2];  // the two source frames being interpolated

bool NextMusicFrame() {
    if (g_chunkPos >= g_chunkLen) {
        g_chunkLen = stb_vorbis_get_samples_short_interleaved(g_music, 2, g_chunk, MUSIC_CHUNK * 2);
        if (g_chunkLen <= 0) {
            stb_vorbis_seek_start(g_music);
            g_chunkLen = stb_vorbis_get_samples_short_interleaved(g_music, 2, g_chunk, MUSIC_CHUNK * 2);
        }
        g_chunkPos = 0;
        if (g_chunkLen <= 0) { g_chunkLen = 0; return false; }
    }
    g_s0[0] = g_s1[0];
    g_s0[1] = g_s1[1];
    g_s1[0] = g_chunk[g_chunkPos * 2];
    g_s1[1] = g_chunk[g_chunkPos * 2 + 1];
    g_chunkPos++;
    return true;
}

void AudioCallback(void*, Uint8* stream, int len) {
    static std::vector<int32_t> mix;
    const int frames = len / 4;
    mix.assign((size_t)frames * 2, 0);
    if (g_music && !g_musicPaused) {
        const int vol = 205 * g_config.musicVolume / 10;  // 0.8 in 8.8
        for (int i = 0; i < frames; i++) {
            const int f = (int)(g_musicFrac >> 8);  // 0..255
            for (int c = 0; c < 2; c++) mix[i * 2 + c] += ((g_s0[c] * (256 - f) + g_s1[c] * f) >> 8) * vol >> 8;
            g_musicFrac += g_musicStep;
            bool ok = true;
            while (g_musicFrac >= 0x10000 && ok) { g_musicFrac -= 0x10000; ok = NextMusicFrame(); }
            if (!ok) break;
        }
    }
    const int vol = 141 * g_config.sfxVolume / 10;  // 0.55 in 8.8
    for (auto& slot : g_sounds)
        for (auto& v : slot.voices) {
            if (!v.on) continue;
            for (int i = 0; i < frames; i++) {  // 22050 -> 44100: each sample twice
                size_t p = v.pos >> 1;
                if (p >= slot.data.size()) { v.on = false; break; }
                int s = slot.data[p] * vol >> 8;
                mix[i * 2] += s;
                mix[i * 2 + 1] += s;
                v.pos++;
            }
        }
    int16_t* out = (int16_t*)stream;
    for (int i = 0; i < frames * 2; i++) out[i] = (int16_t)std::max(-32768, std::min(32767, (int)mix[i]));
}
}  // namespace

void SoundInit() {
    // JSoundList order: index -> (resource id, simultaneous buffers)
    static const int ids[18][2] = {{0x8e, 1}, {0x90, 2}, {0x8f, 2}, {0x91, 1}, {0xb6, 1}, {0xb7, 1},
        {0xb8, 1}, {0xb9, 1}, {0xba, 1}, {0xc9, 1}, {0xca, 1}, {0xcb, 1}, {0xd5, 1}, {0xf3, 1},
        {0xf5, 1}, {0x112, 1}, {0x111, 1}, {0x136, 1}};
    std::vector<SoundSlot> sounds(18);
    for (int i = 0; i < 18; i++) {
        SoundSlot& slot = sounds[i];
        slot.voices.resize(ids[i][1]);
        std::vector<uint8_t> f;
        if (!LoadFile(DataPath("sfx/" + std::to_string(ids[i][0]) + ".wav"), f)) continue;
        size_t p = 12;
        int bits = 8;
        while (p + 8 <= f.size()) {
            uint32_t id = f[p] | f[p + 1] << 8 | f[p + 2] << 16 | (uint32_t)f[p + 3] << 24;
            uint32_t sz = f[p + 4] | f[p + 5] << 8 | f[p + 6] << 16 | (uint32_t)f[p + 7] << 24;
            if (id == 0x20746d66 && p + 8 + 16 <= f.size()) bits = f[p + 8 + 14];
            if (id == 0x61746164) {
                size_t end = std::min(f.size(), p + 8 + (size_t)sz);
                for (size_t q = p + 8; q + bits / 8 <= end; q += bits / 8)
                    slot.data.push_back(bits == 8 ? (int16_t)((f[q] - 128) * 256) : (int16_t)(f[q] | f[q + 1] << 8));
                break;
            }
            p += 8 + ((sz + 1) & ~1u);
        }
    }
    SDL_LockAudio();
    g_sounds.swap(sounds);
    SDL_UnlockAudio();
    for (int t = 1; t <= 3; t++) {
        char name[32];
        snprintf(name, sizeof name, "music/music%02d.ogg", t);
        if (!LoadFile(DataPath(name), g_musicData[t])) fprintf(stderr, "PetWings: missing %s\n", name);
    }
}

void SoundPlay(unsigned index) {
    if (!g_audioOk || index >= g_sounds.size()) return;
    SDL_LockAudio();
    SoundSlot& slot = g_sounds[index];
    if (!slot.voices.empty() && !slot.data.empty()) {
        Voice& v = slot.voices[slot.next];
        slot.next = (slot.next + 1) % slot.voices.size();
        v.on = true;
        v.pos = 0;
    }
    SDL_UnlockAudio();
}

void StopMidi() {
    if (!g_audioOk) return;
    SDL_LockAudio();
    if (g_music) stb_vorbis_close(g_music);
    g_music = nullptr;
    SDL_UnlockAudio();
}

void PlayMidi(int track) {
    if (!g_audioOk || track < 1 || track > 3 || g_musicData[track].empty()) return;
    StopMidi();
    int err = 0;
    stb_vorbis* v = stb_vorbis_open_memory(g_musicData[track].data(), (int)g_musicData[track].size(), &err, nullptr);
    if (!v) return;
    SDL_LockAudio();
    g_music = v;
    g_musicStep = (uint32_t)(((uint64_t)stb_vorbis_get_info(v).sample_rate << 16) / AUDIO_RATE);
    g_musicFrac = 0;
    g_chunkLen = g_chunkPos = 0;
    memset(g_s0, 0, sizeof g_s0);
    memset(g_s1, 0, sizeof g_s1);
    g_musicPaused = false;
    SDL_UnlockAudio();
}
void PauseMidi() { g_musicPaused = true; }
void ResumeMidi() { g_musicPaused = false; }

// ======================================================================= main
// Test hook: PETWINGS_TEST=<ticks> PETWINGS_SHOTS=<dir> PETWINGS_START=<episode:level:potions>
// PETWINGS_KEYS="tick:key,..." (key = SDL 1.2 keysym number, pressed for 2 ticks); one BMP every
// PETWINGS_SHOT_EVERY ticks.
static int RunTest(int ticks) {
    const char* shots = getenv("PETWINGS_SHOTS");
    const char* every = getenv("PETWINGS_SHOT_EVERY");
    const int step = every ? std::max(1, atoi(every)) : 50;
    if (const char* s = getenv("PETWINGS_START")) {
        APPDATA* a = GetAppData();
        if (sscanf(s, "%d:%d:%d", &a->startingEpisode, &a->startingGameLevel, &a->startingPotions) == 3) a->gameState = START_GAME;
    }
    std::vector<std::pair<int, int>> keys;
    for (const char* k = getenv("PETWINGS_KEYS"); k && *k;) {
        int t, sym;
        if (sscanf(k, "%d:%d", &t, &sym) == 2) keys.push_back({t, sym});
        k = strchr(k, ',');
        if (k) k++;
    }
    const uint32_t t0 = SDL_GetTicks();
    for (int t = 0; t < ticks && g_running; t++) {
        for (auto& k : keys) {
            SDL_Event e;
            memset(&e, 0, sizeof e);
            e.key.keysym.sym = (SDLKey)k.second;
            if (t == k.first) { e.type = SDL_KEYDOWN; HandleEvent(e); }
            if (t == k.first + 2) { e.type = SDL_KEYUP; HandleEvent(e); }
        }
        if (!g_paused) GameProcess();
        g_frameDirty = true;
        RenderFrame();
        if (shots && t % step == 0) {
            char name[32];
            snprintf(name, sizeof name, "/f%05d.bmp", t);
            SDL_SaveBMP(g_screen, (std::string(shots) + name).c_str());
        }
    }
    fprintf(stderr, "PetWings: test: %d ticks in %u ms, state %d, paused %d, running %d\n", ticks,
            (unsigned)(SDL_GetTicks() - t0), (int)GetAppData()->gameState, g_paused, g_running);
    return 0;
}

int main(int, char**) {
    setvbuf(stderr, nullptr, _IOLBF, 0);
    if (SDL_Init(SDL_INIT_VIDEO | SDL_INIT_AUDIO) != 0) {
        fprintf(stderr, "PetWings: SDL_Init failed (%s), trying without sound\n", SDL_GetError());
        if (SDL_Init(SDL_INIT_VIDEO) != 0) { fprintf(stderr, "PetWings: SDL_Init: %s\n", SDL_GetError()); return 1; }
    }
    SDL_ShowCursor(SDL_DISABLE);
    g_video = SDL_SetVideoMode(SCR_W, SCR_H, 32, SDL_HWSURFACE);
    if (!g_video) { fprintf(stderr, "PetWings: SDL_SetVideoMode: %s\n", SDL_GetError()); SDL_Quit(); return 1; }
    const SDL_PixelFormat* pf = g_video->format;
    g_screen = SDL_CreateRGBSurface(SDL_SWSURFACE, SCR_W, SCR_H, 32, pf->Rmask, pf->Gmask, pf->Bmask, 0);
    if (!g_screen) { fprintf(stderr, "PetWings: no frame surface: %s\n", SDL_GetError()); SDL_Quit(); return 1; }
    char driver[32] = "?";
    SDL_VideoDriverName(driver, sizeof driver);
    fprintf(stderr, "PetWings: video %dx%d %d bpp, driver %s\n", g_video->w, g_video->h, pf->BitsPerPixel, driver);
    if (!LoadPalette()) {
        fprintf(stderr, "PetWings: game data not found (%s)\n", DataPath("gfx/106.bmp").c_str());
        SDL_Quit();
        return 1;
    }
    BuildColorTables();
    LoadConfig();
    LangLoad("en");

    SDL_AudioSpec want;
    memset(&want, 0, sizeof want);
    want.freq = AUDIO_RATE;
    want.format = AUDIO_S16SYS;
    want.channels = 2;
    want.samples = 1024;
    want.callback = AudioCallback;
    g_audioOk = SDL_OpenAudio(&want, nullptr) == 0;  // null: SDL converts if the device differs
    fprintf(stderr, g_audioOk ? "PetWings: audio ok\n" : "PetWings: no audio (%s)\n", SDL_GetError());

    Randomize();
    InitSinCosTables32();
    SoundInit();
    LoadRankList();
    FillBufferRect(&g_backBuffer, 0);
    if (g_audioOk) SDL_PauseAudio(0);

    if (const char* t = getenv("PETWINGS_TEST")) {
        RunTest(atoi(t));
    } else {
        uint32_t last = SDL_GetTicks();
        uint32_t accum = 0, logAt = last + 5000, busy = 0, ticks = 0;
        while (g_running) {
            SDL_Event e;
            while (SDL_PollEvent(&e)) HandleEvent(e);
            uint32_t now = SDL_GetTicks();
            accum += std::min<uint32_t>(now - last, 250);  // also covers sleep/resume
            last = now;
            const uint32_t delay = (uint32_t)GetAppData()->delay;
            if (g_paused) accum = 0;
            int steps = 0;
            while (accum >= delay && steps < 5 && g_running && !g_paused) {
                accum -= delay;
                GameProcess();
                g_frameDirty = true;
                steps++;
                ticks++;
            }
            if (steps == 5) accum = 0;
            RenderFrame();
            uint32_t end = SDL_GetTicks();
            busy += end - now;
            if (logAt && (int32_t)(end - logAt) >= 0) {  // one-off performance note for the log
                fprintf(stderr, "PetWings: first 5 s: %u ticks, %u ms busy\n", (unsigned)ticks, (unsigned)busy);
                logAt = 0;
            }
            SDL_Delay(g_frameDirty ? 1 : 4);
        }
    }
    AppShutdown();
    if (g_audioOk) SDL_CloseAudio();
    SDL_Quit();
    return 0;
}
